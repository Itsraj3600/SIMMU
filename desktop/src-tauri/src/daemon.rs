use crate::credentials;
use crate::security::{classify_tool, summarize_action, ApprovalStatus, PendingApproval, SecurityTier};
use crate::windows_ops;
use axum::{
    extract::{
        ws::{Message, WebSocket, WebSocketUpgrade},
        ConnectInfo, Path, State,
    },
    http::{HeaderMap, StatusCode},
    response::IntoResponse,
    routing::{get, post},
    Json, Router,
};
use chrono::Utc;
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::collections::HashMap;
use std::net::{IpAddr, Ipv4Addr, SocketAddr};
use std::sync::Arc;
use subtle::ConstantTimeEq;
use tauri::{AppHandle, Emitter};
use tokio::sync::RwLock;
use uuid::Uuid;

pub const DAEMON_PORT: u16 = 18877;
pub const PREFERRED_TAILSCALE_IP: Ipv4Addr = Ipv4Addr::new(100, 98, 67, 23);

#[derive(Debug, Clone, Serialize)]
pub struct DaemonStatus {
    pub running: bool,
    pub bound_addresses: Vec<String>,
    pub tailscale_ip: Option<String>,
    pub port: u16,
    pub token_configured: bool,
    pub pending_approvals: usize,
    pub permission_level: u8,
}

#[derive(Clone)]
pub struct DaemonState {
    pub app: AppHandle,
    pub approvals: Arc<RwLock<HashMap<String, PendingApproval>>>,
    pub bound_addresses: Arc<RwLock<Vec<String>>>,
    pub tailscale_ip: Arc<RwLock<Option<String>>>,
    pub permission_level: Arc<RwLock<u8>>,
}

#[derive(Deserialize)]
struct ToolCallRequest {
    name: String,
    #[serde(default)]
    arguments: Value,
    #[serde(default)]
    permission_level: Option<u8>,
    #[serde(default)]
    god_mode: Option<bool>,
}

pub fn is_tailscale_or_loopback(ip: IpAddr) -> bool {
    match ip {
        IpAddr::V4(v4) => {
            if v4.is_loopback() {
                return true;
            }
            // Tailscale CGNAT range: 100.64.0.0/10 (100.64.0.0 - 100.127.255.255)
            let octets = v4.octets();
            octets[0] == 100 && (octets[1] & 0b1100_0000) == 64
        }
        IpAddr::V6(v6) => v6.is_loopback(),
    }
}

pub fn detect_tailscale_ipv4() -> Option<Ipv4Addr> {
    let ifaces = local_ip_address::list_afinet_netifas().ok()?;
    let mut found_fallback: Option<Ipv4Addr> = None;
    for (_name, ip) in ifaces {
        if let IpAddr::V4(v4) = ip {
            if v4 == PREFERRED_TAILSCALE_IP {
                return Some(v4);
            }
            let octets = v4.octets();
            if octets[0] == 100 && (octets[1] & 0b1100_0000) == 64 && found_fallback.is_none() {
                found_fallback = Some(v4);
            }
        }
    }
    found_fallback
}

fn verify_peer_and_auth(
    peer: SocketAddr,
    headers: &HeaderMap,
    require_token: bool,
) -> Result<(), (StatusCode, Json<Value>)> {
    if !is_tailscale_or_loopback(peer.ip()) {
        return Err((
            StatusCode::FORBIDDEN,
            Json(json!({
                "ok": false,
                "error": "peer_ip_rejected",
                "detail": "Only Tailscale (100.64.0.0/10) and loopback peers are permitted."
            })),
        ));
    }

    if !require_token {
        return Ok(());
    }

    let expected = credentials::get_maintenance_token()
        .ok()
        .flatten()
        .unwrap_or_default();
    if expected.is_empty() {
        return Err((
            StatusCode::UNAUTHORIZED,
            Json(json!({
                "ok": false,
                "error": "maintenance_token_not_configured",
                "detail": "Set windows_maintenance_token in Simmu Desktop Settings (Windows Credential Manager)."
            })),
        ));
    }

    let provided = headers
        .get("authorization")
        .and_then(|v| v.to_str().ok())
        .and_then(|s| s.strip_prefix("Bearer "))
        .map(str::trim)
        .unwrap_or("");

    let valid = provided.as_bytes().len() == expected.as_bytes().len()
        && bool::from(provided.as_bytes().ct_eq(expected.as_bytes()));

    if !valid {
        return Err((
            StatusCode::UNAUTHORIZED,
            Json(json!({ "ok": false, "error": "invalid_bearer_token" })),
        ));
    }

    Ok(())
}

async fn health_handler(
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    State(state): State<DaemonState>,
) -> impl IntoResponse {
    if let Err(err) = verify_peer_and_auth(peer, &headers, false) {
        return err.into_response();
    }
    let bound = state.bound_addresses.read().await.clone();
    let ts_ip = state.tailscale_ip.read().await.clone();
    let token_set = credentials::get_maintenance_token()
        .ok()
        .flatten()
        .is_some();
    Json(json!({
        "ok": true,
        "service": "simmu-desktop-daemon",
        "version": "2.0.0",
        "host": "KiratsPC",
        "tailscale_ip": ts_ip,
        "bound_addresses": bound,
        "auth_configured": token_set,
        "peer": peer.ip().to_string(),
        "timestamp": Utc::now().to_rfc3339(),
    }))
    .into_response()
}

async fn call_tool_handler(
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    State(state): State<DaemonState>,
    Json(req): Json<ToolCallRequest>,
) -> impl IntoResponse {
    if let Err(err) = verify_peer_and_auth(peer, &headers, true) {
        return err.into_response();
    }

    let (tier, reason) = classify_tool(&req.name, &req.arguments);
    let local_perm = *state.permission_level.read().await;
    let effective_god_mode =
        local_perm >= 4 || req.permission_level.unwrap_or(0) >= 4 || req.god_mode.unwrap_or(false);

    match tier {
        SecurityTier::HardRestricted => (
            StatusCode::FORBIDDEN,
            Json(json!({
                "ok": false,
                "tier": "hard_restricted",
                "error": reason.unwrap_or_else(|| "Blocked by Hard-Restricted security policy".to_string())
            })),
        )
            .into_response(),
        SecurityTier::Autonomous => {
            let tool_name = req.name.clone();
            let tool_args = req.arguments.clone();
            let result = tokio::task::spawn_blocking(move || {
                windows_ops::execute_tool(&tool_name, &tool_args)
            })
            .await;
            match result {
                Ok(Ok(data)) => Json(data).into_response(),
                Ok(Err(e)) => (
                    StatusCode::BAD_REQUEST,
                    Json(json!({ "ok": false, "error": e })),
                )
                    .into_response(),
                Err(e) => (
                    StatusCode::INTERNAL_SERVER_ERROR,
                    Json(json!({ "ok": false, "error": format!("Task join error: {e}") })),
                )
                    .into_response(),
            }
        }
        SecurityTier::Guarded if effective_god_mode => {
            let tool_name = req.name.clone();
            let tool_args = req.arguments.clone();
            let result = tokio::task::spawn_blocking(move || {
                windows_ops::execute_tool(&tool_name, &tool_args)
            })
            .await;
            match result {
                Ok(Ok(data)) => Json(data).into_response(),
                Ok(Err(e)) => (
                    StatusCode::BAD_REQUEST,
                    Json(json!({ "ok": false, "error": e })),
                )
                    .into_response(),
                Err(e) => (
                    StatusCode::INTERNAL_SERVER_ERROR,
                    Json(json!({ "ok": false, "error": format!("Task join error: {e}") })),
                )
                    .into_response(),
            }
        }
        SecurityTier::Guarded => {
            let id = Uuid::new_v4().to_string();
            let approval = PendingApproval {
                id: id.clone(),
                tool: req.name.clone(),
                arguments: req.arguments.clone(),
                summary: summarize_action(&req.name, &req.arguments),
                peer_ip: peer.ip().to_string(),
                created_at: Utc::now(),
                status: ApprovalStatus::Pending,
                result: None,
            };
            state.approvals.write().await.insert(id.clone(), approval.clone());
            let _ = state.app.emit("simmu://approval-requested", &approval);
            (
                StatusCode::ACCEPTED,
                Json(json!({
                    "ok": true,
                    "requires_approval": true,
                    "tier": "guarded",
                    "approval_id": id,
                    "summary": approval.summary,
                    "status": "pending",
                })),
            )
                .into_response()
        }
    }
}

async fn list_approvals_handler(
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    State(state): State<DaemonState>,
) -> impl IntoResponse {
    if let Err(err) = verify_peer_and_auth(peer, &headers, true) {
        return err.into_response();
    }
    let items: Vec<PendingApproval> = state.approvals.read().await.values().cloned().collect();
    Json(json!({ "ok": true, "approvals": items })).into_response()
}

async fn approve_handler(
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path(id): Path<String>,
    State(state): State<DaemonState>,
) -> impl IntoResponse {
    if let Err(err) = verify_peer_and_auth(peer, &headers, true) {
        return err.into_response();
    }
    match resolve_approval(&state, &id, true).await {
        Ok(item) => Json(json!({ "ok": true, "approval": item })).into_response(),
        Err(e) => (StatusCode::NOT_FOUND, Json(json!({ "ok": false, "error": e }))).into_response(),
    }
}

async fn deny_handler(
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path(id): Path<String>,
    State(state): State<DaemonState>,
) -> impl IntoResponse {
    if let Err(err) = verify_peer_and_auth(peer, &headers, true) {
        return err.into_response();
    }
    match resolve_approval(&state, &id, false).await {
        Ok(item) => Json(json!({ "ok": true, "approval": item })).into_response(),
        Err(e) => (StatusCode::NOT_FOUND, Json(json!({ "ok": false, "error": e }))).into_response(),
    }
}

pub async fn resolve_approval(
    state: &DaemonState,
    id: &str,
    approve: bool,
) -> Result<PendingApproval, String> {
    let entry = {
        let mut map = state.approvals.write().await;
        let item = map.get_mut(id).ok_or_else(|| format!("Approval '{id}' not found"))?;
        if !approve {
            item.status = ApprovalStatus::Denied;
            let cloned = item.clone();
            let _ = state.app.emit("simmu://approval-updated", &cloned);
            return Ok(cloned);
        }
        item.status = ApprovalStatus::Approved;
        item.clone()
    };

    let tool = entry.tool.clone();
    let args = entry.arguments.clone();
    let exec_result =
        tokio::task::spawn_blocking(move || windows_ops::execute_tool(&tool, &args)).await;

    let mut map = state.approvals.write().await;
    if let Some(item) = map.get_mut(id) {
        match exec_result {
            Ok(Ok(val)) => {
                item.status = ApprovalStatus::Executed;
                item.result = Some(val);
            }
            Ok(Err(e)) => {
                item.status = ApprovalStatus::Failed;
                item.result = Some(json!({ "ok": false, "error": e }));
            }
            Err(e) => {
                item.status = ApprovalStatus::Failed;
                item.result = Some(json!({ "ok": false, "error": format!("Join error: {e}") }));
            }
        }
        let cloned = item.clone();
        let _ = state.app.emit("simmu://approval-updated", &cloned);
        return Ok(cloned);
    }
    Err(format!("Approval '{id}' disappeared"))
}

async fn ws_handler(
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    ws: WebSocketUpgrade,
    State(state): State<DaemonState>,
) -> impl IntoResponse {
    if let Err(err) = verify_peer_and_auth(peer, &headers, true) {
        return err.into_response();
    }
    ws.on_upgrade(move |socket| handle_ws(socket, peer, state))
}

async fn handle_ws(mut socket: WebSocket, peer: SocketAddr, state: DaemonState) {
    let _ = socket
        .send(Message::Text(
            json!({ "type": "hello", "service": "simmu-desktop-daemon", "peer": peer.ip().to_string() })
                .to_string(),
        ))
        .await;

    while let Some(Ok(Message::Text(txt))) = socket.recv().await {
        if let Ok(req) = serde_json::from_str::<ToolCallRequest>(&txt) {
            let (tier, reason) = classify_tool(&req.name, &req.arguments);
            let reply = match tier {
                SecurityTier::HardRestricted => json!({
                    "ok": false,
                    "tier": "hard_restricted",
                    "error": reason.unwrap_or_else(|| "Blocked".to_string())
                }),
                SecurityTier::Autonomous => {
                    let n = req.name.clone();
                    let a = req.arguments.clone();
                    match tokio::task::spawn_blocking(move || windows_ops::execute_tool(&n, &a)).await {
                        Ok(Ok(v)) => v,
                        Ok(Err(e)) => json!({ "ok": false, "error": e }),
                        Err(e) => json!({ "ok": false, "error": e.to_string() }),
                    }
                }
                SecurityTier::Guarded => {
                    let id = Uuid::new_v4().to_string();
                    let approval = PendingApproval {
                        id: id.clone(),
                        tool: req.name.clone(),
                        arguments: req.arguments.clone(),
                        summary: summarize_action(&req.name, &req.arguments),
                        peer_ip: peer.ip().to_string(),
                        created_at: Utc::now(),
                        status: ApprovalStatus::Pending,
                        result: None,
                    };
                    state.approvals.write().await.insert(id.clone(), approval.clone());
                    let _ = state.app.emit("simmu://approval-requested", &approval);
                    json!({ "ok": true, "requires_approval": true, "approval_id": id, "summary": approval.summary })
                }
            };
            let _ = socket.send(Message::Text(reply.to_string())).await;
        }
    }
}

pub fn spawn_daemon(state: DaemonState) {
    let router = Router::new()
        .route("/health", get(health_handler))
        .route("/healthz", get(health_handler))
        .route("/v1/call", post(call_tool_handler))
        .route("/v1/approvals", get(list_approvals_handler))
        .route("/v1/approvals/:id/approve", post(approve_handler))
        .route("/v1/approvals/:id/deny", post(deny_handler))
        .route("/ws", get(ws_handler))
        .with_state(state.clone());

    if let Some(ts_ip) = detect_tailscale_ipv4() {
        let ts_str = ts_ip.to_string();
        let st = state.clone();
        tauri::async_runtime::spawn(async move {
            *st.tailscale_ip.write().await = Some(ts_str);
        });
    }
    // Bind 0.0.0.0:18877 (token-protected via windows_maintenance_token + Tailscale/loopback peer check + Firewall restricted to 100.86.4.2)
    let addrs: Vec<SocketAddr> = vec![SocketAddr::new(IpAddr::V4(Ipv4Addr::UNSPECIFIED), DAEMON_PORT)];

    for addr in addrs {
        let app_router = router.clone();
        let st = state.clone();
        tauri::async_runtime::spawn(async move {
            match tokio::net::TcpListener::bind(addr).await {
                Ok(listener) => {
                    st.bound_addresses.write().await.push(addr.to_string());
                    let _ = axum::serve(
                        listener,
                        app_router.into_make_service_with_connect_info::<SocketAddr>(),
                    )
                    .await;
                }
                Err(e) => {
                    eprintln!("Simmu daemon failed to bind {addr}: {e}");
                }
            }
        });
    }
}
