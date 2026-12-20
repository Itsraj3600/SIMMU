#include <jni.h>
#include <android/log.h>
#include <atomic>
#include <mutex>
#include <string>
#include <vector>
#include "llama.h"

#define LOG_TAG "SimmuLlamaJNI"
#define LOGI(...) __android_log_print(ANDROID_LOG_INFO, LOG_TAG, __VA_ARGS__)
#define LOGE(...) __android_log_print(ANDROID_LOG_ERROR, LOG_TAG, __VA_ARGS__)

static std::once_flag g_llama_backend_init_flag;

struct SimmuLlamaHandle {
    llama_model *model = nullptr;
    llama_context *ctx = nullptr;
    std::atomic<bool> cancelRequested{false};
    std::mutex execMutex;
};

extern "C" JNIEXPORT jlong JNICALL
Java_com_kirxt_simmu_offline_LlamaNativeBridge_nativeLoadModel(
        JNIEnv *env,
        jobject /* thiz */,
        jstring jModelPath,
        jint nCtx,
        jint nThreads) {
    const char *modelPath = env->GetStringUTFChars(jModelPath, nullptr);
    if (!modelPath) {
        LOGE("nativeLoadModel: modelPath is null");
        return 0;
    }
    std::string pathStr(modelPath);
    env->ReleaseStringUTFChars(jModelPath, modelPath);

    std::call_once(g_llama_backend_init_flag, []() {
        LOGI("Initializing llama.cpp backend once");
        llama_backend_init();
    });

    llama_model_params mparams = llama_model_default_params();
    llama_model *model = llama_model_load_from_file(pathStr.c_str(), mparams);

    if (!model) {
        LOGE("Failed to load GGUF model from path: %s", pathStr.c_str());
        return 0;
    }

    llama_context_params cparams = llama_context_default_params();
    cparams.n_ctx = static_cast<uint32_t>(nCtx > 0 ? nCtx : 4096);
    cparams.n_batch = 256;
    cparams.n_threads = nThreads > 0 ? nThreads : 4;
    cparams.n_threads_batch = cparams.n_threads;

    llama_context *ctx = llama_init_from_model(model, cparams);
    if (!ctx) {
        LOGE("Failed to create llama_context for %s (n_ctx=%u, threads=%d)", pathStr.c_str(), cparams.n_ctx, cparams.n_threads);
        llama_model_free(model);
        return 0;
    }

    auto *handle = new SimmuLlamaHandle();
    handle->model = model;
    handle->ctx = ctx;
    LOGI("Loaded GGUF model %s successfully (n_ctx=%u, n_batch=%u, threads=%d)", pathStr.c_str(), cparams.n_ctx, cparams.n_batch, cparams.n_threads);
    return reinterpret_cast<jlong>(handle);
}

extern "C" JNIEXPORT void JNICALL
Java_com_kirxt_simmu_offline_LlamaNativeBridge_nativeCancel(
        JNIEnv * /* env */,
        jobject /* thiz */,
        jlong contextPtr) {
    auto *handle = reinterpret_cast<SimmuLlamaHandle *>(contextPtr);
    if (!handle) return;
    handle->cancelRequested.store(true);
    LOGI("Cancel requested for active generation");
}

extern "C" JNIEXPORT void JNICALL
Java_com_kirxt_simmu_offline_LlamaNativeBridge_nativeUnloadModel(
        JNIEnv * /* env */,
        jobject /* thiz */,
        jlong contextPtr) {
    auto *handle = reinterpret_cast<SimmuLlamaHandle *>(contextPtr);
    if (!handle) return;
    handle->cancelRequested.store(true);
    {
        std::lock_guard<std::mutex> lock(handle->execMutex);
        if (handle->ctx) {
            llama_free(handle->ctx);
            handle->ctx = nullptr;
        }
        if (handle->model) {
            llama_model_free(handle->model);
            handle->model = nullptr;
        }
    }
    delete handle;
    LOGI("Unloaded GGUF model and freed native RAM safely");
}

extern "C" JNIEXPORT void JNICALL
Java_com_kirxt_simmu_offline_LlamaNativeBridge_nativeGenerateStream(
        JNIEnv *env,
        jobject /* thiz */,
        jlong contextPtr,
        jstring jPrompt,
        jfloat temperature,
        jfloat topP,
        jint maxTokens,
        jobject callback) {
    auto *handle = reinterpret_cast<SimmuLlamaHandle *>(contextPtr);
    jclass cbClass = env->GetObjectClass(callback);
    jmethodID onToken = env->GetMethodID(cbClass, "onToken", "(Ljava/lang/String;)V");
    jmethodID onComplete = env->GetMethodID(cbClass, "onComplete", "()V");
    jmethodID onError = env->GetMethodID(cbClass, "onError", "(Ljava/lang/String;)V");

    if (!handle) {
        jstring err = env->NewStringUTF("Model context not loaded");
        env->CallVoidMethod(callback, onError, err);
        env->DeleteLocalRef(err);
        return;
    }

    std::lock_guard<std::mutex> lock(handle->execMutex);
    if (!handle->ctx || !handle->model) {
        jstring err = env->NewStringUTF("Model context was unloaded");
        env->CallVoidMethod(callback, onError, err);
        env->DeleteLocalRef(err);
        return;
    }
    handle->cancelRequested.store(false);

    const char *promptCStr = env->GetStringUTFChars(jPrompt, nullptr);
    std::string prompt(promptCStr ? promptCStr : "");
    if (promptCStr) env->ReleaseStringUTFChars(jPrompt, promptCStr);

    const llama_vocab *vocab = llama_model_get_vocab(handle->model);
    std::vector<llama_token> tokens(prompt.size() + 16);
    int nTokens = llama_tokenize(
            vocab, prompt.c_str(), static_cast<int32_t>(prompt.size()),
            tokens.data(), static_cast<int32_t>(tokens.size()), true, true);
    if (nTokens < 0) {
        tokens.resize(-nTokens);
        nTokens = llama_tokenize(
                vocab, prompt.c_str(), static_cast<int32_t>(prompt.size()),
                tokens.data(), static_cast<int32_t>(tokens.size()), true, true);
    }
    tokens.resize(std::max(0, nTokens));

    llama_kv_self_clear(handle->ctx);
    if (handle->cancelRequested.load()) {
        env->CallVoidMethod(callback, onComplete);
        return;
    }

    llama_batch batch = llama_batch_get_one(tokens.data(), static_cast<int32_t>(tokens.size()));
    if (llama_decode(handle->ctx, batch) != 0) {
        jstring err = env->NewStringUTF("Prompt decode failed");
        env->CallVoidMethod(callback, onError, err);
        env->DeleteLocalRef(err);
        return;
    }

    auto sparams = llama_sampler_chain_default_params();
    llama_sampler *sampler = llama_sampler_chain_init(sparams);
    llama_sampler_chain_add(sampler, llama_sampler_init_top_p(topP, 1));
    llama_sampler_chain_add(sampler, llama_sampler_init_temp(temperature));
    llama_sampler_chain_add(sampler, llama_sampler_init_dist(LLAMA_DEFAULT_SEED));

    const int limit = maxTokens > 0 ? maxTokens : 256;
    for (int i = 0; i < limit; ++i) {
        if (handle->cancelRequested.load()) {
            LOGI("Generation loop cancelled at token %d", i);
            break;
        }
        llama_token next = llama_sampler_sample(sampler, handle->ctx, -1);
        if (llama_vocab_is_eog(vocab, next)) break;

        char piece[256];
        int len = llama_token_to_piece(vocab, next, piece, sizeof(piece) - 1, 0, true);
        if (len > 0) {
            piece[len] = '\0';
            jstring jPiece = env->NewStringUTF(piece);
            if (jPiece) {
                env->CallVoidMethod(callback, onToken, jPiece);
                env->DeleteLocalRef(jPiece);
            }
        }

        if (handle->cancelRequested.load()) break;
        llama_batch nextBatch = llama_batch_get_one(&next, 1);
        if (llama_decode(handle->ctx, nextBatch) != 0) break;
    }

    llama_sampler_free(sampler);
    env->CallVoidMethod(callback, onComplete);
}
