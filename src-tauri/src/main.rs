// Prevents additional console window on Windows in release, DO NOT REMOVE!!
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

fn main() {
  #[cfg(target_os = "linux")]
  unsafe {
    // Sanitize Snap sandbox environment variables that break host GTK/WebKit
    for var in [
      "GSETTINGS_SCHEMA_DIR",
      "GIO_MODULE_DIR",
      "GTK_PATH",
      "GTK_EXE_PREFIX",
      "GTK_IM_MODULE_FILE",
      "LOCPATH",
    ] {
      if let Ok(val) = std::env::var(var) {
        if val.contains("/snap/code") || val.contains("/snap/") {
          std::env::remove_var(var);
        }
      }
    }

    if let Ok(val) = std::env::var("XDG_DATA_DIRS") {
      let filtered: Vec<&str> = val
        .split(':')
        .filter(|part| !part.contains("/snap/code"))
        .collect();
      if filtered.is_empty() {
        std::env::set_var("XDG_DATA_DIRS", "/usr/local/share:/usr/share");
      } else {
        std::env::set_var("XDG_DATA_DIRS", filtered.join(":"));
      }
    }
  }

  app_lib::run();
}
