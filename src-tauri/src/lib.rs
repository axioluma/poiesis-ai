use std::net::TcpStream;
use std::process::{Child, Command};
use std::sync::{Arc, Mutex};
use std::time::Duration;
use tauri::Manager;

#[cfg(unix)]
use std::os::unix::process::CommandExt;

fn terminate_child(child: &mut Child) {
  let pid = child.id() as i32;
  log::info!("Terminating spawned Poiesis backend process group (PGID: {})...", pid);
  #[cfg(unix)]
  unsafe {
    libc::kill(-pid, libc::SIGTERM);
  }
  let _ = child.kill();
  let _ = child.wait();
  #[cfg(unix)]
  unsafe {
    libc::kill(-pid, libc::SIGKILL);
  }
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
  let backend_child: Arc<Mutex<Option<Child>>> = Arc::new(Mutex::new(None));
  let backend_child_setup = backend_child.clone();
  let backend_child_win = backend_child.clone();
  let backend_child_exit = backend_child.clone();

  let app = tauri::Builder::default()
    .setup(move |app| {
      if cfg!(debug_assertions) {
        app.handle().plugin(
          tauri_plugin_log::Builder::default()
            .level(log::LevelFilter::Info)
            .build(),
        )?;
      }

      // Check if backend is already active on port 8000
      let is_running = TcpStream::connect_timeout(
        &"127.0.0.1:8000".parse().unwrap(),
        Duration::from_millis(300),
      )
      .is_ok();

      if !is_running {
        log::info!("Poiesis backend not detected on port 8000. Spawning backend process...");

        // Check for bundled binary in executable directory or parent
        let current_exe = std::env::current_exe().unwrap_or_default();
        let exe_dir = current_exe.parent().unwrap_or(std::path::Path::new(""));

        let candidate_paths = [
          exe_dir.join("poiesis-backend"),
          exe_dir.join("poiesis-backend").join("poiesis-backend"),
          exe_dir.join("binaries").join("poiesis-backend").join("poiesis-backend"),
          std::path::PathBuf::from("src-tauri/binaries/poiesis-backend/poiesis-backend"),
        ];

        let binary_path = candidate_paths.into_iter().find(|p| p.is_file());

        let rel_root = if std::path::Path::new("pyproject.toml").exists() {
          std::path::PathBuf::from(".")
        } else if std::path::Path::new("../pyproject.toml").exists() {
          std::path::PathBuf::from("..")
        } else {
          std::path::PathBuf::from(".")
        };
        let project_root = std::fs::canonicalize(&rel_root).unwrap_or(rel_root);

        let mut cmd = if let Some(bin) = binary_path {
          let mut c = Command::new(bin);
          c.current_dir(&project_root);
          c.arg("--api");
          c
        } else if cfg!(debug_assertions) {
          // Development fallback: Prefer direct virtualenv python over uv supervisor
          let venv_python = project_root.join(".venv/bin/python");
          if venv_python.is_file() {
            let mut c = Command::new(&venv_python);
            c.current_dir(&project_root);
            c.args(["-m", "poiesis.main", "--api"]);
            c
          } else {
            let mut c = Command::new("uv");
            c.current_dir(&project_root);
            c.args(["run", "python", "-m", "poiesis.main", "--api"]);
            c
          }
        } else {
          Command::new("false")
        };
        cmd.env("PYTHONUNBUFFERED", "1");
        cmd.stdout(std::process::Stdio::inherit());
        cmd.stderr(std::process::Stdio::inherit());

        #[cfg(unix)]
        {
          cmd.process_group(0);
        }

        #[cfg(target_os = "linux")]
        unsafe {
          cmd.pre_exec(|| {
            libc::prctl(libc::PR_SET_PDEATHSIG, libc::SIGTERM);
            Ok(())
          });
        }

        match cmd.spawn() {
          Ok(child_proc) => {
            log::info!("Spawned Poiesis backend process (PID: {})", child_proc.id());
            if let Ok(mut lock) = backend_child_setup.lock() {
              *lock = Some(child_proc);
            }
          }
          Err(err) => {
            log::error!("Failed to spawn Poiesis backend process: {}", err);
          }
        }
      } else {
        log::info!("Poiesis backend is already running on port 8000.");
      }

      Ok(())
    })
    .on_window_event(move |window, event| {
      if let tauri::WindowEvent::CloseRequested { .. } = event {
        if let Ok(mut lock) = backend_child_win.lock() {
          if let Some(mut child) = lock.take() {
            terminate_child(&mut child);
          }
        }
        window.app_handle().exit(0);
      }
    })
    .build(tauri::generate_context!())
    .expect("error while building tauri application");

  app.run(move |_app_handle, event| {
    if let tauri::RunEvent::Exit | tauri::RunEvent::ExitRequested { .. } = event {
      if let Ok(mut lock) = backend_child_exit.lock() {
        if let Some(mut child) = lock.take() {
          terminate_child(&mut child);
        }
      }
    }
  });
}
