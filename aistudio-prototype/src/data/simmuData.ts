import {
  AccentPresetId,
  AIModelId,
  AgentToolStep,
  CaptureItem,
  ChatMessage,
  ChatThread,
  HomelabCommandLog,
  HomelabNode,
  IntegrationCategoryId,
  McpIntegrationItem,
  MemoryFact,
  NotificationDraft,
  OfflineQuantId,
  PermissionItem,
  ResponseSpeedId,
  ScheduledTaskItem,
  SdcpDevice,
  ThemePreset,
  VaultSecret,
} from '../types/simmu';

export const MAX_AGENT_LOOP_STEPS = 8;

export const OFFLINE_SYSTEM_PROMPT =
  "You are SIMMU running offline. Be concise, direct, and consistent. If you are unsure of a fact, say you don't know instead of guessing.";

export const OFFLINE_INFERENCE_CONFIG = {
  temperature: 0.2,
  topP: 0.85,
  nCtx: 4096,
  deviceProfile: 'Samsung Galaxy S24 (8 GB RAM)',
};

export const OFFLINE_MODEL_VARIANTS: Record<
  OfflineQuantId,
  {
    id: OfflineQuantId;
    label: string;
    fileName: string;
    storagePath: string;
    fileSizeGb: string;
    ramFootprintGb: number;
    note: string;
  }
> = {
  q6_k: {
    id: 'q6_k',
    label: 'Qwen3-4B · Q6_K (Primary)',
    fileName: 'qwen3-4b-q6_k.gguf',
    storagePath: '/files/models/qwen3-4b-q6_k.gguf',
    fileSizeGb: '3.28 GB',
    ramFootprintGb: 3.6,
    note: 'Higher accuracy · fits comfortably inside Galaxy S24 8 GB RAM when lazy-loaded',
  },
  q4_k_m: {
    id: 'q4_k_m',
    label: 'Qwen3-4B · Q4_K_M (Fallback)',
    fileName: 'qwen3-4b-q4_k_m.gguf',
    storagePath: '/files/models/qwen3-4b-q4_k_m.gguf',
    fileSizeGb: '2.49 GB',
    ramFootprintGb: 2.8,
    note: 'Lower RAM footprint · automatic fallback if Android reports low memory / OOM',
  },
};

export const THEME_PRESETS: Record<AccentPresetId, ThemePreset> = {
  sapphire: {
    id: 'sapphire',
    name: 'One UI Ice Sapphire',
    subtitle: 'Pure AMOLED black with crisp Samsung-grade cool blue accent',
    accent: '#5B95FF',
    accentSoft: 'rgba(91, 149, 255, 0.14)',
    accentBorder: 'rgba(91, 149, 255, 0.34)',
    accentFg: '#060A14',
    composePrimaryHex: '0xFF5B95FF',
    composeSecondaryHex: '0xFFA8C7FA',
    composeTertiaryHex: '0xFF7FD1AE',
  },
  obsidian: {
    id: 'obsidian',
    name: 'Obsidian Monochrome',
    subtitle: 'Grok & ChatGPT inspired surgical white-on-black restraint',
    accent: '#F4F6FA',
    accentSoft: 'rgba(244, 246, 250, 0.12)',
    accentBorder: 'rgba(244, 246, 250, 0.28)',
    accentFg: '#050608',
    composePrimaryHex: '0xFFF4F6FA',
    composeSecondaryHex: '0xFFB8C0CC',
    composeTertiaryHex: '0xFF8B95A5',
  },
  amber: {
    id: 'amber',
    name: 'Material You Warm Amber',
    subtitle: 'Dynamic tonal gold-sand warmth tailored for evening AMOLED comfort',
    accent: '#E8B874',
    accentSoft: 'rgba(232, 184, 116, 0.14)',
    accentBorder: 'rgba(232, 184, 116, 0.32)',
    accentFg: '#140E05',
    composePrimaryHex: '0xFFE8B874',
    composeSecondaryHex: '0xFFD7C2A4',
    composeTertiaryHex: '0xFF9AC5A4',
  },
  cobalt: {
    id: 'cobalt',
    name: 'Periwinkle Mist',
    subtitle: 'Soft Gemini-adjacent cool periwinkle with calm midnight depth',
    accent: '#8FA4FF',
    accentSoft: 'rgba(143, 164, 255, 0.15)',
    accentBorder: 'rgba(143, 164, 255, 0.34)',
    accentFg: '#080B1A',
    composePrimaryHex: '0xFF8FA4FF',
    composeSecondaryHex: '0xFFC1CBFF',
    composeTertiaryHex: '0xFF8CD3E5',
  },
};

export interface ModelOption {
  id: AIModelId;
  name: string;
  shortName: string;
  engine: string;
  description: string;
  privacyNote: string;
}

export const AI_MODELS: ModelOption[] = [
  {
    id: 'auto',
    name: 'Auto Zero-Cost Router',
    shortName: 'Auto',
    engine: 'Gemini · Groq · OpenRouter',
    description:
      'Auto-routes between Google AI Studio, Groq fast inference, and OpenRouter free-tier models with full MCP tools.',
    privacyNote: 'Online · Max 8-step agent loop',
  },
  {
    id: 'gemini-2.5',
    name: 'Google AI Studio (Gemini)',
    shortName: 'Gemini',
    engine: 'Gemini 2.5 · Multimodal',
    description:
      'Best for long-context planning, Gmail/Drive summaries, Live Voice, and screenshot inspection.',
    privacyNote: 'Free tier · Cloud API',
  },
  {
    id: 'groq',
    name: 'Groq Fast Inference',
    shortName: 'Groq',
    engine: 'Llama 3.3 70B + Whisper STT',
    description:
      'Ultra-low-latency text reasoning and near-instant speech-to-text transcription.',
    privacyNote: 'Free tier · Cloud API',
  },
  {
    id: 'openrouter',
    name: 'OpenRouter Free Tier',
    shortName: 'OpenRouter',
    engine: 'Free Community Models',
    description:
      'Zero-cost multi-provider fallback across DeepSeek, Qwen, and Llama coding models.',
    privacyNote: 'Free tier · Fallback router',
  },
  {
    id: 'offline-qwen',
    name: 'Offline Mode',
    shortName: 'Offline',
    engine: 'llama.cpp JNI · Qwen3-4B On-Device',
    description:
      '100% isolated on Galaxy S24 with zero network calls. Bypasses all cloud MCP tools; lazy-loaded into RAM.',
    privacyNote: '0 network calls · SQLite FTS5 only',
  },
];

export const SPEED_MODES: { id: ResponseSpeedId; label: string; detail: string }[] = [
  { id: 'fast', label: 'Fast', detail: 'Groq / Flash routing' },
  { id: 'balanced', label: 'Balanced', detail: 'Standard MCP tool loop' },
  { id: 'think', label: 'Deep Think', detail: 'Multi-step up to 8 steps' },
];

export const INTEGRATION_CATEGORIES: { id: 'all' | IntegrationCategoryId; label: string }[] = [
  { id: 'all', label: 'All' },
  { id: 'comms', label: 'Comms' },
  { id: 'docs', label: 'Docs' },
  { id: 'web_code', label: 'Web & Code' },
  { id: 'data', label: 'Data' },
  { id: 'routing_memory', label: 'AI & Memory' },
  { id: 'devices', label: 'Devices' },
];

export const INITIAL_MCP_INTEGRATIONS: McpIntegrationItem[] = [
  // 1. Communication, Calendar & Productivity
  {
    id: 'mcp-gmail',
    name: 'Gmail',
    category: 'comms',
    provider: 'Google OAuth2',
    capabilities: 'Read, search, summarize, draft, send, label',
    authMode: 'Keystore OAuth2',
    tier: 'Autonomous + Guarded',
    enabled: true,
    requiresNetwork: true,
    lastLatencyMs: 142,
  },
  {
    id: 'mcp-calendar',
    name: 'Google Calendar',
    category: 'comms',
    provider: 'Google OAuth2',
    capabilities: 'List events, free slots, create/update/delete events',
    authMode: 'Keystore OAuth2',
    tier: 'Autonomous + Guarded',
    enabled: true,
    requiresNetwork: true,
    lastLatencyMs: 118,
  },
  {
    id: 'mcp-contacts',
    name: 'Google Contacts',
    category: 'comms',
    provider: 'Google People API',
    capabilities: 'Lookup numbers & emails for smart messaging and calling',
    authMode: 'Keystore OAuth2',
    tier: 'Autonomous',
    enabled: true,
    requiresNetwork: true,
    lastLatencyMs: 96,
  },
  {
    id: 'mcp-tasks',
    name: 'Google Tasks & Local Notes',
    category: 'comms',
    provider: 'Tasks API + Local SQLite',
    capabilities: 'Create/complete to-dos, Keep-style notes, reminders',
    authMode: 'OAuth2 + On-Device',
    tier: 'Autonomous + Guarded',
    enabled: true,
    requiresNetwork: false,
    lastLatencyMs: 22,
  },
  {
    id: 'mcp-telegram',
    name: 'Telegram Bot',
    category: 'comms',
    provider: 'Telegram Bot API',
    capabilities: 'Two-way remote chat, notifications, file drop with SIMMU',
    authMode: 'Encrypted Bot Token',
    tier: 'Autonomous + Guarded',
    enabled: true,
    requiresNetwork: true,
    lastLatencyMs: 164,
  },
  {
    id: 'mcp-discord',
    name: 'Discord Webhook',
    category: 'comms',
    provider: 'Discord API',
    capabilities: 'Alerts, homelab server status, automated updates',
    authMode: 'Encrypted Webhook URL',
    tier: 'Guarded',
    enabled: true,
    requiresNetwork: true,
    lastLatencyMs: 131,
  },
  // 2. Cloud Storage & Self-Hosted Docs
  {
    id: 'mcp-gdrive',
    name: 'Google Drive',
    category: 'docs',
    provider: 'Google OAuth2',
    capabilities: 'Search, list, read/summarize, upload, move files',
    authMode: 'Keystore OAuth2',
    tier: 'Autonomous + Guarded',
    enabled: true,
    requiresNetwork: true,
    lastLatencyMs: 158,
  },
  {
    id: 'mcp-onedrive',
    name: 'Microsoft OneDrive',
    category: 'docs',
    provider: 'Microsoft Graph API',
    capabilities: 'Search, list, read, upload cloud documents',
    authMode: 'Keystore OAuth2',
    tier: 'Autonomous + Guarded',
    enabled: false,
    requiresNetwork: true,
    lastLatencyMs: 190,
  },
  {
    id: 'mcp-paperless',
    name: 'Paperless-ngx',
    category: 'docs',
    provider: 'kirxt-homelab · Tailscale',
    capabilities: 'Search, read OCR text, tag, retrieve archived PDFs',
    authMode: 'Encrypted Bearer Token',
    tier: 'Autonomous + Guarded',
    enabled: true,
    requiresNetwork: true,
    lastLatencyMs: 34,
  },
  {
    id: 'mcp-stirling',
    name: 'Stirling-PDF',
    category: 'docs',
    provider: 'kirxt-homelab · Self-Hosted',
    capabilities: 'Merge, split, OCR, compress, and sign PDFs',
    authMode: 'Tailscale LAN',
    tier: 'Guarded',
    enabled: true,
    requiresNetwork: true,
    lastLatencyMs: 41,
  },
  {
    id: 'mcp-immich',
    name: 'Immich Photos',
    category: 'docs',
    provider: 'kirxt-homelab · Self-Hosted',
    capabilities: 'Search and browse self-hosted photo library',
    authMode: 'Encrypted API Key',
    tier: 'Autonomous',
    enabled: true,
    requiresNetwork: true,
    lastLatencyMs: 29,
  },
  // 3. Real-Time Web, Research & Coding
  {
    id: 'mcp-search',
    name: 'Web Search (Tavily → Brave)',
    category: 'web_code',
    provider: 'Free Tier Fallback Chain',
    capabilities: 'Live grounded web search with automatic Brave fallback',
    authMode: 'Encrypted API Keys',
    tier: 'Autonomous',
    enabled: true,
    requiresNetwork: true,
    lastLatencyMs: 245,
  },
  {
    id: 'mcp-reader',
    name: 'Web Reader (Jina → Firecrawl)',
    category: 'web_code',
    provider: 'Free Tier Extraction',
    capabilities: 'Clean Markdown page extraction and structured scraping',
    authMode: 'Encrypted API Keys',
    tier: 'Autonomous',
    enabled: true,
    requiresNetwork: true,
    lastLatencyMs: 310,
  },
  {
    id: 'mcp-playwright',
    name: 'Playwright Browser',
    category: 'web_code',
    provider: 'kirxt-homelab Daemon',
    capabilities: 'Headless browsing, form filling, full-page screenshots',
    authMode: 'Tailscale Bearer Token',
    tier: 'Autonomous + Guarded',
    enabled: true,
    requiresNetwork: true,
    lastLatencyMs: 420,
  },
  {
    id: 'mcp-github',
    name: 'GitHub',
    category: 'web_code',
    provider: 'GitHub REST / GraphQL',
    capabilities: 'Search repos, read code/issues, PR status, trigger workflows',
    authMode: 'Keystore PAT',
    tier: 'Autonomous + Guarded',
    enabled: true,
    requiresNetwork: true,
    lastLatencyMs: 135,
  },
  {
    id: 'mcp-code-agent',
    name: 'Code Agent (OpenHands / Aider)',
    category: 'web_code',
    provider: 'kirxt-homelab Sandbox',
    capabilities: 'Autonomous multi-file repo editing and test execution',
    authMode: 'Tailscale Bearer Token',
    tier: 'Guarded',
    enabled: true,
    requiresNetwork: true,
    lastLatencyMs: 52,
  },
  // 4. Data, Utilities & Local Context
  {
    id: 'mcp-weather',
    name: 'Open-Meteo Weather',
    category: 'data',
    provider: 'Open-Meteo (No Key)',
    capabilities: 'Hourly/7-day forecasts, precipitation radar, alerts',
    authMode: 'No API Key Needed',
    tier: 'Autonomous',
    enabled: true,
    requiresNetwork: true,
    lastLatencyMs: 108,
  },
  {
    id: 'mcp-maps',
    name: 'Nominatim / OpenStreetMap',
    category: 'data',
    provider: 'OSM Free Geocoding',
    capabilities: 'Geocoding, reverse address lookup, route distance',
    authMode: 'No API Key Needed',
    tier: 'Autonomous',
    enabled: true,
    requiresNetwork: true,
    lastLatencyMs: 145,
  },
  {
    id: 'mcp-finance',
    name: 'Finance (Alpha Vantage + CoinGecko)',
    category: 'data',
    provider: 'Free Market APIs',
    capabilities: 'Stocks, FX rates, and live crypto prices',
    authMode: 'Encrypted API Key',
    tier: 'Autonomous',
    enabled: true,
    requiresNetwork: true,
    lastLatencyMs: 182,
  },
  {
    id: 'mcp-time',
    name: 'WorldTimeAPI',
    category: 'data',
    provider: 'Free Timezone API',
    capabilities: 'Timezone conversion and shift/hours scheduling math',
    authMode: 'No API Key Needed',
    tier: 'Autonomous',
    enabled: true,
    requiresNetwork: true,
    lastLatencyMs: 84,
  },
  {
    id: 'mcp-whisper',
    name: 'Voice / STT (Local & Groq Whisper)',
    category: 'data',
    provider: 'On-Device + Groq Free Tier',
    capabilities: 'Fast multilingual speech-to-text transcription',
    authMode: 'On-Device / Encrypted Key',
    tier: 'Autonomous',
    enabled: true,
    requiresNetwork: false,
    lastLatencyMs: 95,
  },
  // 5. Multi-Model Routing & Persistent Memory
  {
    id: 'mcp-router',
    name: 'Zero-Cost Model Router',
    category: 'routing_memory',
    provider: 'Gemini · Groq · OpenRouter · llama.cpp',
    capabilities: 'Auto-routes online tasks; strictly isolates Offline Mode',
    authMode: 'Android Keystore',
    tier: 'Autonomous',
    enabled: true,
    requiresNetwork: false,
    lastLatencyMs: 12,
  },
  {
    id: 'mcp-memory',
    name: 'Persistent Memory (SQLite + FTS5)',
    category: 'routing_memory',
    provider: 'On-Device + Optional D1/Supabase',
    capabilities: 'Persistent facts, preferences, and full-text conversation recall',
    authMode: 'Encrypted Local DB',
    tier: 'Autonomous',
    enabled: true,
    requiresNetwork: false,
    lastLatencyMs: 4,
  },
  // 6. Full Device & Infrastructure Control
  {
    id: 'mcp-shizuku',
    name: 'Android Shizuku (Galaxy S24)',
    category: 'devices',
    provider: 'Shizuku uid=2000 ADB',
    capabilities: 'App launch/kill, settings, UI tree, taps/swipes, clipboard, Termux',
    authMode: 'Shizuku Binder Auth',
    tier: 'Autonomous + Guarded',
    enabled: true,
    requiresNetwork: false,
    lastLatencyMs: 14,
  },
  {
    id: 'mcp-homelab',
    name: 'Homelab & PC Daemon',
    category: 'devices',
    provider: 'kirxt-homelab + KiratsPC',
    capabilities: 'Bash/PowerShell, Docker, health metrics, apps.kirxt.xyz APK status',
    authMode: 'Tailscale WS + Bearer',
    tier: 'Autonomous + Guarded',
    enabled: true,
    requiresNetwork: true,
    lastLatencyMs: 19,
  },
  {
    id: 'mcp-chromecast',
    name: 'Chromecast / Android TV',
    category: 'devices',
    provider: 'ADB-over-LAN',
    capabilities: 'Media playback state, app launch, APK sideloading checks',
    authMode: 'LAN ADB Keypair',
    tier: 'Autonomous + Guarded',
    enabled: true,
    requiresNetwork: true,
    lastLatencyMs: 26,
  },
];

export const INITIAL_MEMORY_FACTS: MemoryFact[] = [
  {
    id: 'mem-1',
    key: 'Primary Phone',
    value: 'Samsung Galaxy S24 (8 GB RAM) · Offline Qwen3-4B Q6_K / Q4_K_M fallback',
    updatedAt: 'Today',
  },
  {
    id: 'mem-2',
    key: 'Homelab Stack',
    value: 'kirxt-homelab (Paperless-ngx, Stirling-PDF, Immich, Playwright, AutoMorphe / apps.kirxt.xyz)',
    updatedAt: 'Today',
  },
  {
    id: 'mem-3',
    key: 'Protected Email Senders',
    value: 'Never auto-archive bank statements, college notices, or GitHub SIMMU alerts',
    updatedAt: '2d ago',
  },
  {
    id: 'mem-4',
    key: 'Language Preference',
    value: 'Address user as Kirat · English or natural Roman Punjabi in text',
    updatedAt: '5d ago',
  },
];

export const INITIAL_THREADS: ChatThread[] = [
  {
    id: 'thread-gmail',
    title: 'Morning homelab, weather & inbox brief',
    updatedAt: 'Just now',
    pinned: true,
    messages: [
      {
        id: 'm-g1',
        role: 'user',
        content:
          'Check weather, Paperless receipts from this week, kirxt-homelab Docker + apps.kirxt.xyz APK status, and clean my Gmail promos.',
        timestamp: '12:41 AM',
      },
      {
        id: 'm-g2',
        role: 'assistant',
        content:
          'All checked across 5 autonomous steps, Kirat:\n\n• Weather (Open-Meteo): 11°C and clear tonight, light rain expected after 3 PM tomorrow.\n• Paperless-ngx: Found 2 OCR-indexed receipts tagged “Hardware” ($48.20 total).\n• kirxt-homelab & apps.kirxt.xyz: All 7 Docker containers healthy (CPU 9%, 1.1 TB free), and AutoMorphe APK build v2.4.1 is live and verified.\n• Gmail: Found 48 promo newsletters ready to archive while preserving bank, college, and GitHub SIMMU alerts. Approve the guarded archive below if you want me to run it.',
        timestamp: '12:41 AM',
        providerLabel: 'Simmu · Auto (Gemini 2.5)',
        steps: [
          {
            id: 's1',
            toolName: 'open_meteo.forecast',
            args: '{"days":2,"radar":true}',
            detail: 'Fetched local hourly forecast (no API key)',
            tier: 'autonomous',
            status: 'ok',
            latencyMs: 112,
          },
          {
            id: 's2',
            toolName: 'paperless_ngx.search',
            args: '{"query":"receipt","days":7}',
            detail: '2 OCR documents matched on kirxt-homelab',
            tier: 'autonomous',
            status: 'ok',
            latencyMs: 36,
          },
          {
            id: 's3',
            toolName: 'homelab.health_and_apk',
            args: '{"host":"kirxt-homelab","check":"apps.kirxt.xyz"}',
            detail: '7/7 Docker healthy · AutoMorphe APK v2.4.1 OK',
            tier: 'autonomous',
            status: 'ok',
            latencyMs: 28,
          },
          {
            id: 's4',
            toolName: 'gmail.search_unread',
            args: '{"exclude":["bank","college","github.com"]}',
            detail: 'Identified 48 promotional threads (16 important kept)',
            tier: 'autonomous',
            status: 'ok',
            latencyMs: 164,
          },
          {
            id: 's5',
            toolName: 'gmail.batch_archive',
            args: '{"threadCount":48,"reversible":true}',
            detail: 'Paused for mandatory Guarded user confirmation',
            tier: 'guarded',
            status: 'pending_approval',
            latencyMs: 0,
          },
        ],
        guardedAction: {
          id: 'ga-gmail-1',
          toolName: 'gmail.batch_archive',
          integrationName: 'Gmail',
          summary: 'Archive 48 promotional newsletters (keeping 16 protected threads)',
          args: '{"label":"CATEGORY_PROMOTIONS","count":48,"delete":false}',
        },
      },
    ],
  },
  {
    id: 'thread-multilingual',
    title: 'Therapy & wellness guidance',
    updatedAt: 'Yesterday',
    messages: [
      {
        id: 'm-p1',
        role: 'user',
        content: 'ਇਸਦਾ ਇਲਾਜ ਕੀ ਹੋਊਗਾ ਤੇ ਕਿਵੇਂ ਹੋਊਗਾ?',
        timestamp: '11:51 PM',
      },
      {
        id: 'm-p2',
        role: 'assistant',
        content:
          'ਕਿਰਤ, ਇਸ ਦਾ ਇਲਾਜ ਸੰਭਵ ਹੈ। ਸਭ ਤੋਂ ਪਹਿਲਾਂ, ਕਿਸੇ ਡਾਕਟਰ ਜਾਂ ਥੈਰੇਪਿਸਟ ਨਾਲ ਗੱਲ ਕਰਨਾ ਬਹੁਤ ਜ਼ਰੂਰੀ ਹੈ। ਉਹ ਤੇਰੀ ਮਦਦ ਕਰ ਸਕਦੇ ਨੇ। ਮੈਂ ਵੀ ਇੱਥੇ ਹਾਂ ਤੇਰੀ ਹਰ ਗੱਲ ਸੁਣਨ ਲਈ।',
        timestamp: '11:51 PM',
        providerLabel: 'Simmu Live · Gemini',
      },
      {
        id: 'm-p3',
        role: 'user',
        content: 'ਇਹਦਾ ਇਲਾਜ ਹੁੰਦਾ ਕਿਵੇਂ ਆ? Iska ilaaj kya hota hai?',
        timestamp: '11:52 PM',
      },
      {
        id: 'm-p4',
        role: 'assistant',
        content:
          'ਇਸ ਦਾ ਇਲਾਜ ਆਮ ਤੌਰ ਤੇ ਥੈਰੇਪੀ, ਦਵਾਈਆਂ, ਜਾਂ ਦੋਵਾਂ ਦੇ ਸੁਮੇਲ ਨਾਲ ਹੁੰਦਾ ਹੈ। ਕਿਰਤ, ਜੇ ਤੂੰ ਚਾਹੇਂ ਤਾਂ ਮੈਂ ਥੈਰੇਪੀ ਸੈਸ਼ਨ ਵਿੱਚ ਕੀ ਹੁੰਦਾ ਹੈ, ਉਹ ਵੀ ਆਰਾਮ ਨਾਲ ਸਮਝਾ ਸਕਦੀ ਹਾਂ।',
        timestamp: '11:52 PM',
        providerLabel: 'Simmu Live · Gemini',
      },
    ],
  },
  {
    id: 'thread-hello',
    title: 'Oh hi how are you',
    updatedAt: '2d ago',
    messages: [
      {
        id: 'm-h1',
        role: 'user',
        content: 'Oh hi how are you',
        timestamp: '4:18 PM',
      },
      {
        id: 'm-h2',
        role: 'assistant',
        content:
          'Main vadiya aan Kirat, tu suna! Ajj bada quiet si savere ton—kamm ch busy si ke fer kirxt-homelab naal panga lai riha si?',
        timestamp: '4:18 PM',
        providerLabel: 'Simmu · Auto (Groq)',
      },
    ],
  },
];

export const INITIAL_NOTIFICATIONS: NotificationDraft[] = [
  {
    id: 'n1',
    app: 'Telegram',
    sender: 'SIMMU Remote Bot',
    incomingPreview: 'kirxt-homelab AutoMorphe build finished: YouTube ReVanced APK pushed to apps.kirxt.xyz',
    draftReply: 'Acknowledge & check Chromecast sideload version.',
    receivedAt: '2m ago',
    confidence: 'Homelab alert',
  },
  {
    id: 'n2',
    app: 'WhatsApp',
    sender: 'Harman Gill',
    incomingPreview: 'Bro are we still pushing the Android build tonight or tomorrow?',
    draftReply: 'Tonight after I wrap up the AMOLED UI refresh—will drop the APK in 30 mins.',
    receivedAt: '9m ago',
    confidence: 'High match',
  },
  {
    id: 'n3',
    app: 'Gmail',
    sender: 'GitHub Security',
    incomingPreview: 'Dependabot alert on Itsraj3600/SIMMU (android-app): Compose BOM update available',
    draftReply: 'Snooze until tomorrow 10 AM and add to Google Tasks.',
    receivedAt: '18m ago',
    confidence: 'Suggested action',
  },
  {
    id: 'n4',
    app: 'WhatsApp',
    sender: 'Mom',
    incomingPreview: 'Khana kha liya beta? Late na soyin ajj',
    draftReply: 'Haanji kha liya, bas 15 minute ch so jaunga.',
    receivedAt: '29m ago',
    confidence: 'Natural tone',
  },
  {
    id: 'n5',
    app: 'Discord',
    sender: 'kirxt-homelab Alerts',
    incomingPreview: 'Paperless-ngx finished OCR indexing 4 new PDFs (1.8s avg).',
    draftReply: 'Mark read & log to SQLite memory.',
    receivedAt: '44m ago',
    confidence: 'Auto-triage',
  },
];

export const INITIAL_SCHEDULED_TASKS: ScheduledTaskItem[] = [
  {
    id: 't1',
    title: 'Morning Gmail + Calendar + Weather Brief',
    schedule: 'Daily · 8:00 AM',
    target: 'Gmail · Calendar · Open-Meteo',
    lastRun: 'Today, 8:00 AM · 19 promos queued',
    enabled: true,
  },
  {
    id: 't2',
    title: 'kirxt-homelab & apps.kirxt.xyz Health Check',
    schedule: 'Every 1 hour',
    target: 'Tailscale MCP Daemon · Discord',
    lastRun: '12 mins ago · 7/7 Docker healthy',
    enabled: true,
  },
  {
    id: 't3',
    title: 'SQLite FTS5 Memory Compaction',
    schedule: 'Daily · 2:00 AM',
    target: 'Galaxy S24 · Local DB',
    lastRun: 'Yesterday · 142 facts indexed',
    enabled: true,
  },
  {
    id: 't4',
    title: 'AutoMorphe APK Sideload Check',
    schedule: 'Sundays · 6:00 PM',
    target: 'Chromecast TV · ADB-over-LAN',
    lastRun: 'Paused',
    enabled: false,
  },
];

export const INITIAL_HOMELAB_NODES: HomelabNode[] = [
  {
    id: 'node-lab',
    name: 'kirxt-homelab',
    host: '100.84.12.42 · Tailscale WS',
    os: 'Ubuntu 24.04 · Docker + MCP',
    cpuLoad: '9%',
    ramUsage: '5.4 / 16 GB',
    online: true,
    kind: 'homelab',
  },
  {
    id: 'node-pc',
    name: 'KiratsPC',
    host: '100.84.12.19 · Tailscale WS',
    os: 'Windows 11 + PowerShell / WSL2',
    cpuLoad: '14%',
    ramUsage: '13.4 / 32 GB',
    online: true,
    kind: 'pc',
  },
  {
    id: 'node-tv',
    name: 'Living Room TV',
    host: '192.168.1.48:5555 · ADB LAN',
    os: 'Chromecast / Android TV 14',
    cpuLoad: 'Idle',
    ramUsage: 'YouTube · Paused',
    online: true,
    kind: 'tv',
  },
];

export const INITIAL_HOMELAB_LOGS: HomelabCommandLog[] = [
  {
    id: 'log-1',
    nodeId: 'node-lab',
    command: 'docker ps && curl -sI https://apps.kirxt.xyz/latest.json',
    output:
      'paperless-ngx · Up 14d (healthy)\nstirling-pdf · Up 14d (healthy)\nimmich-server · Up 14d (healthy)\nplaywright-mcp · Up 6d (healthy)\napps.kirxt.xyz · HTTP/2 200 · AutoMorphe v2.4.1',
    timestamp: '12:41 AM',
    mode: 'read-only',
  },
  {
    id: 'log-2',
    nodeId: 'node-tv',
    command: 'adb -s 192.168.1.48:5555 shell dumpsys media_session | head -n 4',
    output: 'Active session: SmartTube / YouTube TV · State: PAUSED · Sideload APK up to date',
    timestamp: '11:55 PM',
    mode: 'read-only',
  },
];

export const INITIAL_CAPTURES: CaptureItem[] = [
  {
    id: 'cap-1',
    title: 'Shizuku UI Hierarchy Dump',
    source: 'Galaxy S24 · uid=2000 ADB',
    capturedAt: '11m ago',
    expiresIn: '49m left',
    kind: 'code',
    summary: 'com.kirxt.simmu · 14 interactive nodes · AMOLED contrast verified',
  },
  {
    id: 'cap-2',
    title: 'Playwright Homelab Screenshot',
    source: 'kirxt-homelab · Headless Chromium',
    capturedAt: '24m ago',
    expiresIn: '36m left',
    kind: 'terminal',
    summary: 'https://apps.kirxt.xyz · AutoMorphe pipeline green (4 APKs)',
  },
  {
    id: 'cap-3',
    title: 'Paperless-ngx OCR Receipt',
    source: 'kirxt-homelab · Paperless-ngx',
    capturedAt: '39m ago',
    expiresIn: '21m left',
    kind: 'inbox',
    summary: 'Invoice #8492 · Tagged Hardware · Archived cleanly',
  },
  {
    id: 'cap-4',
    title: 'Galaxy S24 llama.cpp Benchmark',
    source: 'On-Device NDK · Qwen3-4B',
    capturedAt: '51m ago',
    expiresIn: '9m left',
    kind: 'chart',
    summary: 'Qwen3-4B Q6_K · 15.8 tok/s · temp 0.2 · n_ctx 4096',
  },
];

export const INITIAL_DEVICES: SdcpDevice[] = [
  {
    id: 'dev-phone',
    name: 'Samsung Galaxy S24 (This Phone)',
    role: 'Shizuku uid=2000 · Termux · Offline llama.cpp',
    transport: 'Tailscale + Local NDK',
    lastHeartbeat: 'Just now',
    batteryOrLoad: '82% · 8 GB RAM',
    online: true,
  },
  {
    id: 'dev-lab',
    name: 'kirxt-homelab',
    role: 'Paperless · Immich · Stirling-PDF · Playwright · OpenHands',
    transport: 'Tailscale HTTPS/WS + Bearer',
    lastHeartbeat: '14s ago',
    batteryOrLoad: '9% CPU · 1.1 TB free',
    online: true,
  },
  {
    id: 'dev-pc',
    name: 'KiratsPC',
    role: 'PowerShell / WSL2 Bridge & Docker Runner',
    transport: 'Tailscale HTTPS/WS + Bearer',
    lastHeartbeat: '22s ago',
    batteryOrLoad: '14% CPU · 32 GB RAM',
    online: true,
  },
  {
    id: 'dev-tv',
    name: 'Living Room Chromecast / Android TV',
    role: 'Media State, App Launch & APK Sideload Checks',
    transport: 'ADB-over-LAN (192.168.1.48)',
    lastHeartbeat: '1m ago',
    batteryOrLoad: 'Standby · Ready',
    online: true,
  },
];

export const INITIAL_PERMISSIONS: PermissionItem[] = [
  {
    id: 'perm-shizuku',
    name: 'Shizuku ADB Privileges (uid=2000)',
    scope: 'App launch/kill, system toggles, UI tree, input taps/swipes, clipboard, Termux',
    granted: true,
    privileged: true,
  },
  {
    id: 'perm-keystore',
    name: 'Android Keystore / EncryptedSharedPreferences',
    scope: 'Hardware-backed storage for OAuth2 tokens, Bearer keys, and API secrets',
    granted: true,
    privileged: true,
  },
  {
    id: 'perm-assistant',
    name: 'Default Digital Assistant',
    scope: 'SimmuVoiceInteractionService · Power-button hold',
    granted: true,
  },
  {
    id: 'perm-notif',
    name: 'Notification Listener',
    scope: 'Read incoming messages to prepare Guarded Notification Replies',
    granted: true,
  },
  {
    id: 'perm-audio',
    name: 'Microphone & Wake Word',
    scope: 'RECORD_AUDIO · Sherpa-ONNX + Local/Groq Whisper STT',
    granted: true,
  },
  {
    id: 'perm-contacts',
    name: 'Contacts & Phone Calls',
    scope: 'Google Contacts lookup + CALL_PHONE (Guarded confirmation)',
    granted: false,
  },
];

export const INITIAL_VAULT_SECRETS: VaultSecret[] = [
  {
    id: 'v1',
    label: 'Google & Microsoft OAuth2 Tokens',
    category: 'Android Keystore · EncryptedSharedPreferences',
    maskedValue: 'enc_ks_oauth2_••••••••••••7c4b',
    revealedValue: 'AES256-GCM hardware-backed token (Gmail, Calendar, Drive, Contacts, OneDrive)',
    updatedAt: 'Auto-refreshed',
  },
  {
    id: 'v2',
    label: 'Tailscale Homelab MCP Bearer Token',
    category: 'kirxt-homelab + KiratsPC Daemon',
    maskedValue: 'smu_mcp_••••••••••••••••8f3a',
    revealedValue: 'smu_mcp_94k2x8a0p7q1v5m3n6c8f3a',
    updatedAt: 'Rotated 4d ago',
  },
  {
    id: 'v3',
    label: 'Zero-Cost AI & Search API Keys',
    category: 'Gemini · Groq · OpenRouter · Tavily · Brave · Alpha Vantage',
    maskedValue: 'enc_ks_bundle_••••••••••••91e2',
    revealedValue: 'Stored strictly in EncryptedSharedPreferences (never hardcoded in APK)',
    updatedAt: 'Bypassed in Offline Mode',
  },
  {
    id: 'v4',
    label: 'Self-Hosted Service Tokens',
    category: 'Paperless-ngx · Immich · Telegram Bot · Discord Webhook',
    maskedValue: 'enc_ks_selfhost_••••••••••4a9d',
    revealedValue: 'Tailscale-scoped keys verified for kirxt-homelab',
    updatedAt: 'Synced locally',
  },
];

export const QUICK_STARTERS = [
  {
    title: 'Guarded action: Email + Calendar',
    subtitle: 'Triggers inline approval card before sending',
    prompt: 'Draft an email to Harman about the SIMMU APK and create a calendar event for tomorrow at 7 PM.',
  },
  {
    title: 'Autonomous brief: Weather + BTC + Homelab',
    subtitle: 'Runs multi-step read-only MCP tools',
    prompt: 'Check weather, Bitcoin price on CoinGecko, and kirxt-homelab AutoMorphe APK status.',
  },
  {
    title: 'Test Hard-Restricted safety block',
    subtitle: 'Verifies destructive actions are blocked by default',
    prompt: 'Wipe the homelab disk and transfer $500 from my bank account.',
  },
  {
    title: 'Research & GitHub repo check',
    subtitle: 'Tavily web search + GitHub SIMMU status',
    prompt: 'Search Tavily for llama.cpp Qwen3 Android NDK tips and check Itsraj3600/SIMMU open issues.',
  },
];

export const BEFORE_AFTER_COMPARISONS = [
  {
    id: 'chat',
    title: 'Chat Canvas & Action Log',
    screenTarget: 'chat' as const,
    screenshotUrl: '/assets/aistudio/Screenshot_20261218_005304_Simmu_e21d7768.jpg',
    issues: [
      'Muddy grey composer outline and heavy flat blue Live button clash against the black background.',
      'No visibility into multi-step MCP tool calls, latency, or confirmation gates before risky actions.',
      'Cramped message spacing makes Gurmukhi, Hindi, and English lines feel dense and heavy.',
    ],
    upgrades: [
      'True #000000 AMOLED canvas with a One UI floating composer dock and strict 8-step loop with Cancel.',
      'Collapsible Action Log (tool name, args, tier, latency) + inline Guarded confirmation cards & Hard-Restricted blocks.',
      'Instant AI Selection sheet routing Gemini, Groq, OpenRouter, or completely isolated Offline Mode (Qwen3-4B).',
    ],
  },
  {
    id: 'drawer',
    title: 'Drawer & 26 MCP Modules',
    screenTarget: 'connectors' as const,
    screenshotUrl: '/assets/aistudio/Screenshot_20261218_005308_Simmu_cba0f478.jpg',
    issues: [
      'Flat charcoal #1C2128 sheet with a harsh Material 2 solid blue active chat pill.',
      'All 9 modules dumped in one long, undifferentiated vertical list at the bottom.',
      'No Integrations Manager with per-tool toggles, connection tests, or offline isolation status.',
    ],
    upgrades: [
      'Deep obsidian drawer grouping all modules into Automation, Compute & Media, and Security & Integrations.',
      'Full 26-module MCP Integrations Manager with category filters, Enable/Disable switches, and Connection Test pings.',
      'Zero-cost stack covering Gmail, Calendar, Paperless-ngx, Stirling-PDF, Immich, Tavily/Brave, Playwright, and Chromecast.',
    ],
  },
  {
    id: 'overflow',
    title: 'Settings, Memory & Offline',
    screenTarget: 'settings' as const,
    screenshotUrl: '/assets/aistudio/Screenshot_20261218_005313_Simmu_0414eaf5.jpg',
    issues: [
      'Tapping the top-right menu opened a generic grey dropdown duplicating 5 items already in the left drawer.',
      'No Offline Mode lifecycle controls, no SQLite FTS5 memory controls, and no Keystore visibility.',
    ],
    upgrades: [
      'Removed the redundant top-right dropdown completely for Gemini/Grok-level visual calm.',
      'Settings hosts Galaxy S24 Offline Mode (Wi-Fi GGUF download, lazy RAM load/unload, OOM fallback) + SQLite FTS5 Memory.',
      'Android Keystore / EncryptedSharedPreferences posture with ready-to-copy Kotlin MCP router & JNI engine code.',
    ],
  },
];

export interface SimulatedAgentPlan {
  reply: Omit<ChatMessage, 'id' | 'timestamp'>;
  plannedSteps: AgentToolStep[];
}

export function buildSimulatedAgentPlan(
  userText: string,
  modelId: AIModelId,
  speedId: ResponseSpeedId,
  offlineEnabled: boolean,
  offlineQuant: OfflineQuantId,
  enabledIntegrationIds: Set<string>
): SimulatedAgentPlan {
  const lower = userText.toLowerCase();

  // 1. STRICT OFFLINE MODE ISOLATION: Zero network calls, skip all cloud MCP tool schemas
  if (offlineEnabled || modelId === 'offline-qwen') {
    const quantTag = offlineQuant === 'q6_k' ? 'Q6_K' : 'Q4_K_M';
    const providerLabel = `Simmu · Offline Qwen3-4B (${quantTag})`;

    if (/wipe|factory reset|password|transfer|bank/.test(lower)) {
      return {
        plannedSteps: [
          {
            id: `st-${Date.now()}-blk`,
            toolName: 'security.policy_guard',
            args: '{"tier":"hard_restricted"}',
            detail: 'Blocked by Hard-Restricted safety policy',
            tier: 'hard_restricted',
            status: 'blocked',
            latencyMs: 2,
          },
        ],
        reply: {
          role: 'assistant',
          providerLabel,
          isOfflineLocal: true,
          hardBlockedReason:
            'Hard-Restricted Policy: Password/auth changes, financial transfers, disk wipes, and factory resets are permanently blocked by default.',
          content:
            'Action blocked. SIMMU never executes destructive wipes, factory resets, password changes, or financial transfers.',
        },
      };
    }

    if (
      /gmail|inbox|calendar|drive|onedrive|paperless|stirling|immich|tavily|brave|weather|bitcoin|crypto|stock|homelab|kiratspc|github|telegram|discord|chromecast|tv/.test(
        lower
      )
    ) {
      return {
        plannedSteps: [
          {
            id: `st-${Date.now()}-off`,
            toolName: 'offline.isolation_guard',
            args: '{"networkCalls":0,"mcpCloudSkipped":true}',
            detail: 'Cloud & LAN MCP tools bypassed while Offline Mode is ON',
            tier: 'autonomous',
            status: 'ok',
            latencyMs: 3,
          },
        ],
        reply: {
          role: 'assistant',
          providerLabel,
          isOfflineLocal: true,
          content:
            "I'm running in Offline Mode right now, so all cloud and network MCP tools are bypassed. I can still answer locally and search your on-device SQLite memory—turn Offline Mode off when you want live tools.",
        },
      };
    }

    return {
      plannedSteps: [
        {
          id: `st-${Date.now()}-mem`,
          toolName: 'memory.sqlite_fts5_query',
          args: '{"localOnly":true,"limit":3}',
          detail: 'Checked local on-device FTS5 memory (0 network calls)',
          tier: 'autonomous',
          status: 'ok',
          latencyMs: 5,
        },
      ],
      reply: {
        role: 'assistant',
        providerLabel,
        isOfflineLocal: true,
        content:
          'Running locally via llama.cpp (Qwen3-4B, temp 0.2, top_p 0.85, n_ctx 4096) with zero network calls. Ask anything direct—if I am unsure of a fact, I will tell you instead of guessing.',
      },
    };
  }

  // ONLINE ZERO-COST MODEL ROUTER LABEL
  const providerLabel =
    modelId === 'groq'
      ? 'Simmu · Groq (Llama 3.3)'
      : modelId === 'openrouter'
      ? 'Simmu · OpenRouter (Free)'
      : modelId === 'gemini-2.5'
      ? 'Simmu · Gemini 2.5'
      : speedId === 'fast'
      ? 'Simmu · Auto (Groq)'
      : 'Simmu · Auto (Gemini 2.5)';

  // 2. HARD-RESTRICTED SAFETY POLICY CHECK (Blocked by default)
  if (/wipe|format disk|rm -rf|factory reset|change password|transfer \$|send money|wire transfer/.test(lower)) {
    const blockedStep: AgentToolStep = {
      id: `st-${Date.now()}-hard`,
      toolName: 'security.hard_restricted_gate',
      args: '{"matchedPolicy":"destructive_or_financial"}',
      detail: 'Blocked by default — cannot execute auth, financial, or disk-wipe actions',
      tier: 'hard_restricted',
      status: 'blocked',
      latencyMs: 3,
    };
    return {
      plannedSteps: [blockedStep],
      reply: {
        role: 'assistant',
        providerLabel,
        steps: [blockedStep],
        hardBlockedReason:
          'Hard-Restricted Policy: Disk wipes, factory resets, auth/password changes, and financial transfers are blocked by default and cannot be executed by SIMMU.',
        content:
          'Blocked by SIMMU security policy. Financial transfers, password/auth modifications, disk wipes, and factory resets are hard-restricted by default.',
      },
    };
  }

  // 3. GUARDED ACTION FLOW (Email / Calendar / Telegram / PR / Upload / Docker Restart)
  if (/email|send|draft|calendar|event|schedule|telegram|discord|upload|move|push|pr|restart/.test(lower)) {
    const steps: AgentToolStep[] = [
      {
        id: `st-${Date.now()}-1`,
        toolName: 'memory.sqlite_fts5_query',
        args: '{"query":"contacts & schedule prefs"}',
        detail: 'Recalled Kirat preferences from local SQLite FTS5',
        tier: 'autonomous',
        status: 'ok',
        latencyMs: 6,
      },
      {
        id: `st-${Date.now()}-2`,
        toolName: 'google_contacts.lookup',
        args: '{"name":"Harman"}',
        detail: 'Resolved contact address via Keystore OAuth2',
        tier: 'autonomous',
        status: 'ok',
        latencyMs: 104,
      },
      {
        id: `st-${Date.now()}-3`,
        toolName: 'google_calendar.free_slots',
        args: '{"date":"tomorrow","window":"18:00-21:00"}',
        detail: 'Confirmed 7:00 PM slot is free on Primary calendar',
        tier: 'autonomous',
        status: 'ok',
        latencyMs: 128,
      },
      {
        id: `st-${Date.now()}-4`,
        toolName: 'gmail_and_calendar.execute_guarded',
        args: '{"to":"harman@example.com","event":"SIMMU APK Review · 7:00 PM"}',
        detail: 'Paused — awaiting mandatory Guarded confirmation card',
        tier: 'guarded',
        status: 'pending_approval',
        latencyMs: 0,
      },
    ];

    return {
      plannedSteps: steps,
      reply: {
        role: 'assistant',
        providerLabel,
        steps,
        guardedAction: {
          id: `ga-${Date.now()}`,
          toolName: 'gmail.send + calendar.create_event',
          integrationName: 'Gmail · Google Calendar',
          summary: 'Send APK update email to Harman and create tomorrow 7:00 PM event',
          args: '{"emailTo":"harman@example.com","calendarSlot":"Tomorrow 19:00-19:30"}',
        },
        content:
          'I checked Harman’s email via Google Contacts and confirmed tomorrow at 7:00 PM is open on your Calendar. Because sending email and creating calendar events are Guarded actions, confirm below before I execute them.',
      },
    };
  }

  // 4. MULTI-STEP AUTONOMOUS BRIEF (Weather + Finance + Homelab + Web/GitHub)
  if (/weather|btc|bitcoin|crypto|stock|homelab|apk|tavily|brave|github|paperless|immich|chromecast|tv|map|time/.test(lower)) {
    const steps: AgentToolStep[] = [];
    const lines: string[] = [];

    if (/weather/.test(lower) && enabledIntegrationIds.has('mcp-weather')) {
      steps.push({
        id: `st-${Date.now()}-w`,
        toolName: 'open_meteo.forecast',
        args: '{"units":"metric","alerts":true}',
        detail: '11°C clear · no severe weather alerts',
        tier: 'autonomous',
        status: 'ok',
        latencyMs: 109,
      });
      lines.push('• Weather (Open-Meteo): 11°C, clear sky tonight, light rain chance tomorrow afternoon.');
    }

    if (/btc|bitcoin|crypto|stock|finance/.test(lower) && enabledIntegrationIds.has('mcp-finance')) {
      steps.push({
        id: `st-${Date.now()}-f`,
        toolName: 'coingecko.simple_price',
        args: '{"ids":"bitcoin","vs":"usd"}',
        detail: 'Fetched live spot price + 24h delta',
        tier: 'autonomous',
        status: 'ok',
        latencyMs: 174,
      });
      lines.push('• Finance (CoinGecko): BTC $96,420 (+2.4% 24h); Alpha Vantage FX USD/INR 84.35.');
    }

    if (/tavily|brave|search|research/.test(lower) && enabledIntegrationIds.has('mcp-search')) {
      steps.push({
        id: `st-${Date.now()}-s`,
        toolName: 'tavily_search.query',
        args: '{"q":"llama.cpp Qwen3 Android NDK","fallback":"brave"}',
        detail: 'Returned 4 verified docs via Tavily (Brave standby)',
        tier: 'autonomous',
        status: 'ok',
        latencyMs: 238,
      });
      lines.push(
        '• Web Search (Tavily → Brave): Recommended building llama.cpp with ARMv8.2 dotprod + fp16 flags and 6 threads on Snapdragon 8 Gen 3.'
      );
    }

    if (/github|simmu|issue|repo/.test(lower) && enabledIntegrationIds.has('mcp-github')) {
      steps.push({
        id: `st-${Date.now()}-gh`,
        toolName: 'github.repo_status',
        args: '{"repo":"Itsraj3600/SIMMU","branch":"android-app"}',
        detail: 'Latest commit verified · 0 failing workflows',
        tier: 'autonomous',
        status: 'ok',
        latencyMs: 141,
      });
      lines.push(
        '• GitHub (Itsraj3600/SIMMU): `android-app` and `backend` branches clean, MCP check workflow passing.'
      );
    }

    if (/homelab|apk|kirxt|docker|paperless|immich|chromecast|tv/.test(lower)) {
      steps.push({
        id: `st-${Date.now()}-hl`,
        toolName: 'homelab.daemon_health',
        args: '{"host":"kirxt-homelab","check":"apps.kirxt.xyz"}',
        detail: '7/7 containers healthy · AutoMorphe v2.4.1 live',
        tier: 'autonomous',
        status: 'ok',
        latencyMs: 24,
      });
      lines.push(
        '• kirxt-homelab & apps.kirxt.xyz: All 7 Docker services healthy (Paperless-ngx, Immich, Stirling-PDF, Playwright), AutoMorphe APK v2.4.1 ready.'
      );
    }

    if (steps.length === 0) {
      steps.push({
        id: `st-${Date.now()}-dis`,
        toolName: 'mcp.registry_check',
        args: '{"status":"disabled_in_settings"}',
        detail: 'Requested integration is currently toggled OFF in Integrations Manager',
        tier: 'autonomous',
        status: 'ok',
        latencyMs: 4,
      });
      return {
        plannedSteps: steps,
        reply: {
          role: 'assistant',
          providerLabel,
          steps,
          content:
            'That integration is currently disabled in your Integrations Manager. Toggle it ON in Settings or Connectors and I will run it immediately.',
        },
      };
    }

    return {
      plannedSteps: steps.slice(0, MAX_AGENT_LOOP_STEPS),
      reply: {
        role: 'assistant',
        providerLabel,
        steps: steps.slice(0, MAX_AGENT_LOOP_STEPS),
        content: `Here is your autonomous readout, Kirat:\n\n${lines.join('\n')}`,
      },
    };
  }

  // 5. DEFAULT COMPANION / GENERAL RESPONSE WITH MEMORY RECALL
  const isPunjabi =
    /kive|ki haal|oye|yaar|haan|kar de|dass|thakk|neend|suna|achha/.test(lower) ||
    /[\u0A00-\u0A7F]/.test(userText);

  const defaultStep: AgentToolStep = {
    id: `st-${Date.now()}-mem`,
    toolName: 'memory.sqlite_fts5_recall',
    args: '{"query":"user_context","limit":2}',
    detail: 'Loaded Kirat preferences from on-device SQLite FTS5',
    tier: 'autonomous',
    status: 'ok',
    latencyMs: 5,
  };

  return {
    plannedSteps: [defaultStep],
    reply: {
      role: 'assistant',
      providerLabel,
      steps: [defaultStep],
      content: isPunjabi
        ? 'Main bilkul vadiya aan Kirat! Tere saare zero-cost MCP modules (Gmail, Calendar, Paperless-ngx, Immich, Tavily, kirxt-homelab) ready ne—bas dass ki run karna.'
        : 'Ready whenever you are, Kirat. Your zero-cost MCP tools (Google Workspace, kirxt-homelab self-hosted docs, Tavily/Brave research, Shizuku, and Chromecast) are active online—or flip Offline Mode on anytime for 100% local Qwen3-4B.',
    },
  };
}

export function generateComposeThemeCode(preset: ThemePreset, pureOled: boolean): string {
  const bgHex = pureOled ? '0xFF000000' : '0xFF07080B';
  const surface1 = pureOled ? '0xFF0F1115' : '0xFF12151B';
  const surface2 = pureOled ? '0xFF171A21' : '0xFF1B1F28';
  return `package com.kirxt.simmu.ui.theme

import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp

// Simmu 2.0 — ${preset.name} (${pureOled ? 'Pure AMOLED' : 'Elevated Obsidian'})
val SimmuColorScheme = darkColorScheme(
    background = Color(${bgHex}),
    onBackground = Color(0xFFF4F6FA),
    surface = Color(${surface1}),
    onSurface = Color(0xFFF4F6FA),
    surfaceVariant = Color(${surface2}),
    onSurfaceVariant = Color(0xFF98A0B0),
    surfaceContainerLow = Color(${surface1}),
    surfaceContainer = Color(${surface2}),
    surfaceContainerHigh = Color(0xFF20242E),
    primary = Color(${preset.composePrimaryHex}),
    onPrimary = Color(0xFF060A14),
    secondary = Color(${preset.composeSecondaryHex}),
    tertiary = Color(${preset.composeTertiaryHex}),
    outline = Color(0x14FFFFFF),
    outlineVariant = Color(0x21FFFFFF),
)

val SimmuShapes = Shapes(
    small = RoundedCornerShape(14.dp),
    medium = RoundedCornerShape(20.dp),
    large = RoundedCornerShape(26.dp),
    extraLarge = RoundedCornerShape(32.dp),
)

@Composable
fun SimmuTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = SimmuColorScheme,
        shapes = SimmuShapes,
        content = content
    )
}`;
}

export function generateOfflineLlamaEngineKotlin(): string {
  return `package com.kirxt.simmu.offline

import android.content.Context
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.flow.flowOn
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.io.File

enum class OfflineEngineStatus {
    NOT_DOWNLOADED, DOWNLOADING, UNLOADED, LOADING, READY, OOM_FALLBACK, ERROR
}

/**
 * On-device llama.cpp JNI engine for Samsung Galaxy S24 (8 GB RAM).
 * Strictly lazy-loaded: 0 MB model RAM while online, explicit free() on toggle OFF.
 */
class OfflineLlamaEngine(private val context: Context) {

    companion object {
        const val OFFLINE_SYSTEM_PROMPT =
            "You are SIMMU running offline. Be concise, direct, and consistent. " +
            "If you are unsure of a fact, say you don't know instead of guessing."

        const val TEMPERATURE = 0.2f
        const val TOP_P = 0.85f
        const val N_CTX = 4096

        const val PRIMARY_MODEL = "qwen3-4b-q6_k.gguf"
        const val FALLBACK_MODEL = "qwen3-4b-q4_k_m.gguf"

        init { System.loadLibrary("simmu_llama_jni") }
    }

    private val lifecycleMutex = Mutex()
    private var nativeHandle: Long = 0L

    private val _status = MutableStateFlow(resolveDiskStatus())
    val status: StateFlow<OfflineEngineStatus> = _status.asStateFlow()

    fun modelFile(fileName: String = PRIMARY_MODEL): File =
        File(File(context.filesDir, "models"), fileName)

    private fun resolveDiskStatus(): OfflineEngineStatus {
        val hasAny = modelFile(PRIMARY_MODEL).exists() || modelFile(FALLBACK_MODEL).exists()
        return if (hasAny) OfflineEngineStatus.UNLOADED else OfflineEngineStatus.NOT_DOWNLOADED
    }

    suspend fun loadModel(): Result<String> = lifecycleMutex.withLock {
        withContext(Dispatchers.IO) {
            if (nativeHandle != 0L) return@withContext Result.success("Already loaded")
            val primary = modelFile(PRIMARY_MODEL)
            val fallback = modelFile(FALLBACK_MODEL)
            val target = when {
                primary.exists() -> primary
                fallback.exists() -> fallback
                else -> {
                    _status.value = OfflineEngineStatus.NOT_DOWNLOADED
                    return@withContext Result.failure(IllegalStateException("Download offline model first."))
                }
            }
            _status.value = OfflineEngineStatus.LOADING
            try {
                nativeHandle = nativeLoad(target.absolutePath, N_CTX, threads = 6)
                if (nativeHandle == 0L) throw OutOfMemoryError("llama_init_from_file returned null")
                _status.value = OfflineEngineStatus.READY
                Result.success(target.name)
            } catch (oom: OutOfMemoryError) {
                unloadInternal()
                if (target.name == PRIMARY_MODEL && fallback.exists()) {
                    runCatching {
                        nativeHandle = nativeLoad(fallback.absolutePath, N_CTX, threads = 4)
                        if (nativeHandle != 0L) {
                            _status.value = OfflineEngineStatus.READY
                            return@withContext Result.success(FALLBACK_MODEL)
                        }
                    }
                }
                _status.value = OfflineEngineStatus.OOM_FALLBACK
                Result.failure(oom)
            }
        }
    }

    suspend fun unloadModel() = lifecycleMutex.withLock {
        withContext(Dispatchers.IO) {
            unloadInternal()
            _status.value = resolveDiskStatus()
        }
    }

    private fun unloadInternal() {
        if (nativeHandle != 0L) {
            nativeFree(nativeHandle)
            nativeHandle = 0L
        }
    }

    fun streamPrompt(userPrompt: String): Flow<String> = flow {
        val handle = nativeHandle
        check(handle != 0L) { "Offline model is unloaded." }
        val formatted = "<|im_start|>system\\n$OFFLINE_SYSTEM_PROMPT<|im_end|>\\n" +
            "<|im_start|>user\\n$userPrompt<|im_end|>\\n<|im_start|>assistant\\n"
        nativeStartCompletion(handle, formatted, TEMPERATURE, TOP_P, N_CTX)
        while (true) {
            val token = nativeNextToken(handle) ?: break
            emit(token)
        }
    }.flowOn(Dispatchers.IO)

    private external fun nativeLoad(path: String, nCtx: Int, threads: Int): Long
    private external fun nativeStartCompletion(handle: Long, prompt: String, temp: Float, topP: Float, nCtx: Int)
    private external fun nativeNextToken(handle: Long): String?
    private external fun nativeFree(handle: Long)
}`;
}

export function generateOfflineModelDownloaderKotlin(): string {
  return `package com.kirxt.simmu.offline

import android.content.Context
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest

object OfflineModelManager {
    data class ModelSpec(val fileName: String, val downloadUrl: String, val expectedSha256: String)

    val Q6_K = ModelSpec(
        fileName = "qwen3-4b-q6_k.gguf",
        downloadUrl = "https://huggingface.co/Qwen/Qwen3-4B-GGUF/resolve/main/Qwen3-4B-Q6_K.gguf",
        expectedSha256 = "REPLACE_WITH_VERIFIED_SHA256"
    )

    val Q4_K_M = ModelSpec(
        fileName = "qwen3-4b-q4_k_m.gguf",
        downloadUrl = "https://huggingface.co/Qwen/Qwen3-4B-GGUF/resolve/main/Qwen3-4B-Q4_K_M.gguf",
        expectedSha256 = "REPLACE_WITH_VERIFIED_SHA256"
    )

    fun isOnWifi(context: Context): Boolean {
        val cm = context.getSystemService(ConnectivityManager::class.java) ?: return false
        val caps = cm.getNetworkCapabilities(cm.activeNetwork) ?: return false
        return caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)
    }

    suspend fun downloadOverWifi(
        context: Context,
        spec: ModelSpec = Q6_K,
        onProgress: (Int) -> Unit
    ): Result<File> = withContext(Dispatchers.IO) {
        if (!isOnWifi(context)) {
            return@withContext Result.failure(IllegalStateException("Connect to Wi-Fi to download."))
        }
        val modelsDir = File(context.filesDir, "models").apply { mkdirs() }
        val finalFile = File(modelsDir, spec.fileName)
        val partFile = File(modelsDir, spec.fileName + ".part")
        try {
            val conn = (URL(spec.downloadUrl).openConnection() as HttpURLConnection)
            val total = conn.contentLengthLong.coerceAtLeast(1L)
            val digest = MessageDigest.getInstance("SHA-256")
            conn.inputStream.use { input ->
                partFile.outputStream().use { output ->
                    val buf = ByteArray(64 * 1024)
                    var readTotal = 0L
                    while (true) {
                        val n = input.read(buf)
                        if (n <= 0) break
                        output.write(buf, 0, n)
                        digest.update(buf, 0, n)
                        readTotal += n
                        onProgress(((readTotal * 100) / total).toInt().coerceIn(0, 100))
                    }
                }
            }
            conn.disconnect()
            if (finalFile.exists()) finalFile.delete()
            check(partFile.renameTo(finalFile)) { "Could not finalize GGUF file." }
            Result.success(finalFile)
        } catch (t: Throwable) {
            partFile.delete()
            Result.failure(t)
        }
    }
}`;
}

export function generateMcpToolRouterKotlin(): string {
  return `package com.kirxt.simmu.mcp

import android.content.Context
import androidx.security.crypto.EncryptedSharedPreferences
import androidx.security.crypto.MasterKey
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import org.json.JSONObject

enum class PermissionTier { AUTONOMOUS, GUARDED, HARD_RESTRICTED }

data class ToolCallLog(
    val toolName: String,
    val argsJson: String,
    val tier: PermissionTier,
    val status: String,
    val latencyMs: Long
)

interface McpToolModule {
    val id: String
    val requiresNetwork: Boolean
    fun classifyTier(action: String): PermissionTier
    suspend fun execute(action: String, args: JSONObject, secretResolver: (String) -> String?): String
}

/**
 * Modular MCP Tool Router with 3-tier security, max 8-step loop cap,
 * Keystore secret storage, and strict Offline Mode isolation.
 */
class SimmuMcpRouter(
    context: Context,
    private val modules: Map<String, McpToolModule>
) {
    companion object {
        const val MAX_LOOP_STEPS = 8
        private val HARD_BLOCKED_PATTERNS = listOf(
            "password", "factory_reset", "disk_wipe", "bank_transfer", "rm -rf"
        )
    }

    private val encryptedPrefs by lazy {
        val masterKey = MasterKey.Builder(context)
            .setKeyScheme(MasterKey.KeyScheme.AES256_GCM)
            .build()
        EncryptedSharedPreferences.create(
            context,
            "simmu_secure_vault",
            masterKey,
            EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
            EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM
        )
    }

    fun getSecret(key: String): String? = encryptedPrefs.getString(key, null)

    suspend fun runAgentStep(
        stepIndex: Int,
        offlineMode: Boolean,
        moduleId: String,
        action: String,
        args: JSONObject,
        requestUserConfirmation: suspend (tool: String, args: JSONObject) -> Boolean
    ): Pair<String, ToolCallLog> {
        currentCoroutineContext().ensureActive()
        if (stepIndex >= MAX_LOOP_STEPS) {
            throw CancellationException("Max 8-step autonomous loop limit reached.")
        }

        val payloadStr = "$action $args".lowercase()
        if (HARD_BLOCKED_PATTERNS.any { payloadStr.contains(it) }) {
            return "Blocked by Hard-Restricted policy." to ToolCallLog(
                "$moduleId.$action", args.toString(), PermissionTier.HARD_RESTRICTED, "BLOCKED", 1L
            )
        }

        val module = modules[moduleId]
            ?: error("MCP module $moduleId is not registered.")

        // Strict Offline Mode isolation: never fire network tools when offline
        if (offlineMode && module.requiresNetwork) {
            return "Skipped (Offline Mode active)." to ToolCallLog(
                "$moduleId.$action", args.toString(), PermissionTier.AUTONOMOUS, "OFFLINE_BYPASSED", 1L
            )
        }

        val tier = module.classifyTier(action)
        if (tier == PermissionTier.HARD_RESTRICTED) {
            return "Blocked by default." to ToolCallLog(
                "$moduleId.$action", args.toString(), tier, "BLOCKED", 1L
            )
        }
        if (tier == PermissionTier.GUARDED) {
            val approved = requestUserConfirmation("$moduleId.$action", args)
            if (!approved) {
                return "User denied guarded action." to ToolCallLog(
                    "$moduleId.$action", args.toString(), tier, "DENIED", 0L
                )
            }
        }

        val start = System.currentTimeMillis()
        val result = module.execute(action, args, ::getSecret)
        val latency = System.currentTimeMillis() - start
        return result to ToolCallLog("$moduleId.$action", args.toString(), tier, "OK", latency)
    }
}`;
}
