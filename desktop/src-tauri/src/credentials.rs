use keyring::Entry;

const SERVICE_NAME: &str = "xyz.kirxt.simmu.desktop";
const DEVICE_TOKEN_KEY: &str = "simmu_device_token";
const MAINTENANCE_TOKEN_KEY: &str = "windows_maintenance_token";

fn entry(key: &str) -> Result<Entry, String> {
    Entry::new(SERVICE_NAME, key).map_err(|e| format!("Keyring init error: {e}"))
}

pub fn get_device_token() -> Result<Option<String>, String> {
    match entry(DEVICE_TOKEN_KEY)?.get_password() {
        Ok(val) if !val.trim().is_empty() => Ok(Some(val)),
        Ok(_) => Ok(None),
        Err(keyring::Error::NoEntry) => Ok(None),
        Err(e) => Err(format!("Credential read error: {e}")),
    }
}

pub fn set_device_token(token: &str) -> Result<(), String> {
    entry(DEVICE_TOKEN_KEY)?
        .set_password(token.trim())
        .map_err(|e| format!("Credential write error: {e}"))
}

pub fn delete_device_token() -> Result<(), String> {
    match entry(DEVICE_TOKEN_KEY)?.delete_credential() {
        Ok(()) | Err(keyring::Error::NoEntry) => Ok(()),
        Err(e) => Err(format!("Credential delete error: {e}")),
    }
}

pub fn get_maintenance_token() -> Result<Option<String>, String> {
    if let Ok(env_val) = std::env::var("SIMMU_WINDOWS_MAINTENANCE_TOKEN") {
        if !env_val.trim().is_empty() {
            return Ok(Some(env_val.trim().to_string()));
        }
    }
    match entry(MAINTENANCE_TOKEN_KEY)?.get_password() {
        Ok(val) if !val.trim().is_empty() => Ok(Some(val)),
        Ok(_) => Ok(None),
        Err(keyring::Error::NoEntry) => Ok(None),
        Err(e) => Err(format!("Maintenance token read error: {e}")),
    }
}

pub fn set_maintenance_token(token: &str) -> Result<(), String> {
    entry(MAINTENANCE_TOKEN_KEY)?
        .set_password(token.trim())
        .map_err(|e| format!("Maintenance token write error: {e}"))
}
