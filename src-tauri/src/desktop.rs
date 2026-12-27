use tauri::{Manager, menu::MenuBuilder, tray::TrayIconBuilder};
pub fn show(app: &tauri::AppHandle) {
    if let Some(w) = app.get_webview_window("main") {
        let _ = w.show();
        let _ = w.unminimize();
        let _ = w.set_focus();
    }
}
pub fn setup(app: &mut tauri::App) -> Result<(), Box<dyn std::error::Error>> {
    if let Some(window) = app.get_webview_window("main") {
        if let Some(icon) = app.default_window_icon() {
            window.set_icon(icon.clone())?;
        }
    }
    let menu = MenuBuilder::new(app)
        .text("open", "Open Cabo")
        .separator()
        .text("quit", "Quit Cabo")
        .build()?;
    app.manage(menu.clone());
    let tray = TrayIconBuilder::new()
        .icon(app.default_window_icon().unwrap().clone())
        .tooltip("Cabo")
        .menu(&menu)
        .on_menu_event(|app, event| match event.id().as_ref() {
            "open" => show(app),
            "quit" => app.exit(0),
            _ => {}
        })
        .build(app);
    if tray.is_ok()
        && let Some(window) = app.get_webview_window("main")
    {
        let handle = window.clone();
        window.on_window_event(move |event| {
            if let tauri::WindowEvent::CloseRequested { api, .. } = event {
                if handle.hide().is_ok() {
                    api.prevent_close();
                }
            }
        });
    }
    Ok(())
}
