mod plan;
use serde::{Deserialize, Serialize};
use std::{
    collections::{BTreeMap, BTreeSet},
    fs,
    io::{self, Read, Write},
    os::unix::{
        fs::{PermissionsExt, chown},
        net::{UnixListener, UnixStream},
    },
    path::Path,
    sync::mpsc,
    thread,
    time::{Duration, SystemTime, UNIX_EPOCH},
};
use tempfile::NamedTempFile;
type Result<T> = std::result::Result<T, Box<dyn std::error::Error>>;
#[derive(Serialize, Deserialize, Clone, Debug, PartialEq)]
struct Session {
    #[serde(default)]
    scheduled: bool,
    end: u64,
    minutes: u32,
    strict: bool,
    sites: Vec<String>,
}
#[derive(Deserialize)]
struct Request {
    plan: Option<plan::Plan>,
    action: String,
    minutes: u32,
    strict: bool,
    sites: Vec<String>,
}
const BEGIN: &str = "# BEGIN Cabo";
const END: &str = "# END Cabo";
fn render(input: &str, sites: &[String]) -> Result<String> {
    render_lists(input, sites, &[])
}
fn render_lists(input: &str, sites: &[String], always: &[String]) -> Result<String> {
    let mut text = input.to_owned();
    match (input.matches(BEGIN).count(), input.matches(END).count()) {
        (0, 0) => {}
        (1, 1) => {
            let start = input
                .find(&format!("\n{BEGIN}\n"))
                .ok_or("Invalid start marker")?;
            let end = input
                .find(&format!("\n{END}\n"))
                .ok_or("Invalid end marker")?;
            if end <= start {
                return Err("Invalid marker order".into());
            }
            text.replace_range(start..end + END.len() + 2, "");
        }
        _ => return Err("Ambiguous markers".into()),
    }
    if sites.len() > 256 || always.len() > 256 {
        return Err("Maximum 256 sites".into());
    }
    let mut names = BTreeSet::new();
    for site in sites.iter().chain(always) {
        if site.len() > 253
            || !site.contains('.')
            || site
                .rsplit('.')
                .next()
                .unwrap()
                .bytes()
                .all(|b| b.is_ascii_digit())
            || site.split('.').any(|s| {
                s.is_empty()
                    || s.len() > 63
                    || s.starts_with('-')
                    || s.ends_with('-')
                    || !s
                        .bytes()
                        .all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'-')
            })
        {
            return Err("Invalid domain".into());
        }
        for prefix in ["", "www.", "m.", "mobile.", "music.", "app."] {
            let name = format!("{prefix}{site}");
            if name.len() <= 253 {
                names.insert(name);
            }
        }
    }
    if !names.is_empty() {
        text.push_str(&format!("\n{BEGIN}\n"));
        for n in names {
            text.push_str(&format!("0.0.0.0 {n}\n:: {n}\n"))
        }
        text.push_str(&format!("{END}\n"));
    }
    Ok(text)
}
fn save(path: &Path, data: &[u8], mode: u32) -> Result<()> {
    let mut file = NamedTempFile::new_in(path.parent().unwrap())?;
    file.write_all(data)?;
    file.as_file()
        .set_permissions(fs::Permissions::from_mode(mode))?;
    file.as_file().sync_all()?;
    file.persist(path)?;
    fs::File::open(path.parent().unwrap())?.sync_all()?;
    Ok(())
}
struct Engine<'a> {
    hosts: &'a Path,
    state: &'a Path,
}
impl Engine<'_> {
    fn pauses(&self) -> Result<BTreeMap<String, u64>> {
        match fs::read(self.state.with_file_name("pauses.json")) {
            Ok(data) => Ok(serde_json::from_slice(&data)?),
            Err(e) if e.kind() == io::ErrorKind::NotFound => Ok(BTreeMap::new()),
            Err(e) => Err(e.into()),
        }
    }
    fn permanent(&self) -> Result<Vec<String>> {
        match fs::read(self.state.with_file_name("permanent.json")) {
            Ok(data) => Ok(serde_json::from_slice(&data)?),
            Err(e) if e.kind() == io::ErrorKind::NotFound => Ok(vec![]),
            Err(e) => Err(e.into()),
        }
    }
    fn run(&self, now: u64, req: Option<Request>) -> Result<Option<Session>> {
        let previous: Option<Session> = match fs::read(self.state) {
            Ok(bytes) => serde_json::from_slice(&bytes)?,
            Err(e) if e.kind() == io::ErrorKind::NotFound => None,
            Err(e) => return Err(e.into()),
        };
        let current = self.permanent()?;
        let saved_pauses = self.pauses()?;
        let mut pauses = saved_pauses.clone();
        let mut permanent = current.clone();
        let mut next = previous.clone().filter(|s| s.end > now);
        let mut triggered = None;
        if next.is_none()
            && let Some(mut p) = self.plan()?
            && let Some((date, s)) = p.due(now)
        {
            p.fired = Some(date);
            triggered = Some(p);
            next = Some(s);
        }
        if let Some(r) = req {
            let locked = next.as_ref().is_some_and(|s| s.strict);
            match r.action.as_str() {
                "read" => {}
                "set_permanent" if !locked => permanent = r.sites,
                "pause_permanent" | "resume_permanent"
                    if !locked && r.sites.len() == 1 && permanent.contains(&r.sites[0]) =>
                {
                    let site = &r.sites[0];
                    if r.action == "pause_permanent" {
                        pauses.insert(site.clone(), now + 30 * 60_000);
                    } else {
                        pauses.remove(site);
                    }
                }
                "start" if next.is_none() && (1..=180).contains(&r.minutes) => {
                    next = Some(Session {
                        scheduled: false,
                        end: now + r.minutes as u64 * 60000,
                        minutes: r.minutes,
                        strict: r.strict,
                        sites: r.sites,
                    })
                }
                "stop" if !locked => next = None,
                "edit" if !locked && next.is_some() => next.as_mut().unwrap().sites = r.sites,
                _ => return Err("Action unavailable during the current session.".into()),
            }
        }
        let meta = fs::symlink_metadata(self.hosts)?;
        if !meta.is_file() {
            return Err("The hosts file must be a regular file.".into());
        }
        let old = fs::read_to_string(self.hosts)?;
        pauses.retain(|site, end| *end > now && permanent.contains(site));
        if permanent.len() > 256 {
            return Err("Maximum 256 sites".into());
        }
        let enabled: Vec<_> = permanent
            .iter()
            .filter(|site| !pauses.contains_key(*site))
            .cloned()
            .collect();
        let updated = render_lists(
            &old,
            next.as_ref().map_or(&[], |s| s.sites.as_slice()),
            &enabled,
        )?;
        if saved_pauses != pauses {
            save(
                &self.state.with_file_name("pauses.json"),
                &serde_json::to_vec(&pauses)?,
                0o600,
            )?;
        }
        if current != permanent {
            save(
                &self.state.with_file_name("permanent.json"),
                &serde_json::to_vec(&permanent)?,
                0o600,
            )?;
        }
        // Record intent before changing hosts so restart can reconcile either file.
        if previous != next {
            save(self.state, &serde_json::to_vec(&next)?, 0o600)?
        }
        if updated != old {
            if fs::read_to_string(self.hosts)? != old {
                return Err("The hosts file changed during the operation.".into());
            }
            save(
                self.hosts,
                updated.as_bytes(),
                meta.permissions().mode() & 0o777,
            )?;
        }
        if let Some(p) = triggered {
            self.store_plan(&p)?
        }
        Ok(next)
    }
}
fn now() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_millis() as u64
}
fn request(stream: &UnixStream) -> Result<Request> {
    stream.set_read_timeout(Some(Duration::from_secs(1)))?;
    let mut buf = Vec::new();
    stream.take(100_001).read_to_end(&mut buf)?;
    if buf.len() > 100_000 {
        return Err("Request too large".into());
    }
    Ok(serde_json::from_slice(&buf)?)
}
fn serve(engine: Engine, listener: UnixListener) -> Result<()> {
    let (tx, rx) = mpsc::sync_channel(4);
    thread::spawn(move || {
        for stream in listener.incoming().flatten() {
            let r = request(&stream).map_err(|e| e.to_string());
            if tx.send((stream, r)).is_err() {
                break;
            }
        }
    });
    loop {
        let delay = match engine.run(now(), None) {
            Ok(Some(s)) => Duration::from_millis(s.end.saturating_sub(now()).min(5000)),
            Ok(None) => Duration::from_millis(60000 - now() % 60000),
            Err(e) => {
                eprintln!("{e}");
                Duration::from_secs(2)
            }
        };
        let delay = match engine.pauses()?.values().min() {
            Some(end) => delay.min(Duration::from_millis(end.saturating_sub(now()).max(100))),
            None => delay,
        };
        match rx.recv_timeout(delay) {
            Ok((mut stream, r)) => {
                let result =
                    r.and_then(|req| engine.dispatch(now(), req).map_err(|e| e.to_string()));
                let _ = stream.set_write_timeout(Some(Duration::from_secs(1)));
                let _ = serde_json::to_writer(&mut stream, &result);
            }
            Err(mpsc::RecvTimeoutError::Timeout) => continue,
            Err(_) => return Err("Socket closed".into()),
        }
    }
}
fn main() -> Result<()> {
    if std::env::args().nth(1).as_deref() == Some("--cleanup") {
        let hosts = Path::new("/etc/hosts");
        if !fs::symlink_metadata(hosts)?.is_file() {
            return Err("The hosts file must be a regular file.".into());
        }
        let original = fs::read_to_string(hosts)?;
        let cleaned = render(&original, &[])?;
        if original != cleaned {
            save(
                hosts,
                cleaned.as_bytes(),
                fs::metadata(hosts)?.permissions().mode() & 0o777,
            )?
        }
        return Ok(());
    }
    let uid: u32 = std::env::args().nth(1).ok_or("UID required")?.parse()?;
    let socket = "/run/cabo/control";
    let _ = fs::remove_file(socket);
    let listener = UnixListener::bind(socket)?;
    fs::set_permissions(socket, fs::Permissions::from_mode(0o600))?;
    chown(socket, Some(uid), None)?;
    serve(
        Engine {
            hosts: Path::new("/etc/hosts"),
            state: Path::new("/var/lib/cabo/session.json"),
        },
        listener,
    )
}

#[cfg(test)]
mod tests {
    use super::*;
    fn req(action: &str, strict: bool) -> Option<Request> {
        Some(Request {
            plan: None,
            action: action.into(),
            minutes: 1,
            strict,
            sites: vec!["example.org".into()],
        })
    }
    #[test]
    fn pause_preserves_session_and_expires() -> Result<()> {
        let dir = tempfile::tempdir()?;
        let hosts = dir.path().join("hosts");
        let state = dir.path().join("session.json");
        fs::write(&hosts, "")?;
        let engine = || Engine {
            hosts: &hosts,
            state: &state,
        };
        let mut set = req("set_permanent", false).unwrap();
        set.sites.push("other.test".into());
        engine().dispatch(0, set)?;
        let blocked = || {
            fs::read_to_string(&hosts)
                .unwrap()
                .contains(":: example.org")
        };
        engine().dispatch(1, req("pause_permanent", false).unwrap())?;
        assert!(!blocked() && fs::read_to_string(&hosts)?.contains(":: other.test"));
        engine().run(2, req("resume_permanent", false))?;
        assert!(blocked());
        engine().run(3, req("pause_permanent", false))?;
        engine().run(4, req("start", true))?;
        assert!(blocked());
        assert!(engine().run(5, req("pause_permanent", false)).is_err());
        engine().run(1_800_002, None)?;
        assert!(!blocked());
        engine().run(1_800_003, None)?;
        assert!(blocked() && engine().pauses()?.is_empty());
        Ok(())
    }
    #[test]
    fn permanent_survives_restart_and_expiration() -> Result<()> {
        let dir = tempfile::tempdir()?;
        let hosts = dir.path().join("hosts");
        let state = dir.path().join("session.json");
        let original = "127.0.0.1 localhost\n";
        fs::write(&hosts, original)?;
        let engine = || Engine {
            hosts: &hosts,
            state: &state,
        };
        let set = |sites: Vec<String>| Request {
            action: "set_permanent".into(),
            plan: None,
            strict: false,
            minutes: 0,
            sites,
        };
        engine().dispatch(0, set(vec!["example.org".into(), "always.test".into()]))?;
        fs::write(&hosts, original)?;
        engine().run(1, None)?;
        assert!(fs::read_to_string(&hosts)?.contains(":: always.test"));
        let mut start = req("start", true).unwrap();
        start.sites.push("temporary.test".into());
        engine().run(2, Some(start))?;
        assert_eq!(
            fs::read_to_string(&hosts)?
                .matches(":: example.org\n")
                .count(),
            1
        );
        assert!(engine().dispatch(3, set(vec![])).is_err());
        engine().run(60002, None)?;
        let text = fs::read_to_string(&hosts)?;
        assert!(text.contains(":: example.org") && !text.contains("temporary.test"));
        assert!(
            engine()
                .dispatch(60003, set(vec!["bad\nvalue".into()]))
                .is_err()
        );
        assert_eq!(engine().permanent()?.len(), 2);
        engine().dispatch(60004, set(vec![]))?;
        assert_eq!(fs::read_to_string(hosts)?, original);
        Ok(())
    }
    #[test]
    fn strict_and_restart() -> Result<()> {
        let dir = tempfile::tempdir()?;
        let hosts = dir.path().join("hosts");
        let state = dir.path().join("session");
        let original = "127.0.0.1 localhost\n# no trailing newline";
        fs::write(&hosts, original)?;
        let e = Engine {
            hosts: &hosts,
            state: &state,
        };
        e.run(0, req("start", true))?;
        let data = fs::read_to_string(&hosts)?;
        assert!(data.contains(":: www.example.org\n"));
        assert!(data.contains("0.0.0.0 m.example.org\n"));
        for cmd in ["stop", "edit", "start"] {
            assert!(e.run(1, req(cmd, false)).is_err())
        }
        fs::write(&hosts, original)?;
        let restarted = Engine {
            hosts: &hosts,
            state: &state,
        };
        restarted.run(30000, None)?;
        assert_eq!(fs::read_to_string(&hosts)?, data);
        fs::write(&hosts, format!("{data}# extra\n"))?;
        restarted.run(60000, None)?;
        assert_eq!(fs::read_to_string(&hosts)?, format!("{original}# extra\n"));
        Ok(())
    }
    #[test]
    fn flexible() -> Result<()> {
        let dir = tempfile::tempdir()?;
        let e = Engine {
            hosts: &dir.path().join("hosts"),
            state: &dir.path().join("state"),
        };
        fs::write(e.hosts, "")?;
        e.run(1, req("start", false))?;
        let mut edit = req("edit", false).unwrap();
        edit.sites = vec!["other.org".into()];
        e.run(2, Some(edit))?;
        let data = fs::read_to_string(e.hosts)?;
        assert!(!data.contains("example.org") && data.contains("other.org"));
        e.run(3, req("stop", false))?;
        assert_eq!(fs::read_to_string(e.hosts)?, "");
        Ok(())
    }
    #[test]
    fn invalid() {
        for bad in ["a.b\n127.0.0.1 x", "127.0.0.1", "a..b", "-a.com"] {
            assert!(render("", &[bad.into()]).is_err())
        }
        assert!(render(BEGIN, &[]).is_err());
    }
    #[test]
    fn ipc_and_automatic_expiry() -> Result<()> {
        let dir = tempfile::tempdir()?;
        let hosts = dir.path().join("hosts");
        let state = dir.path().join("state");
        let socket = dir.path().join("socket");
        fs::write(&hosts, "original\n")?;
        let e = Engine {
            hosts: &hosts,
            state: &state,
        };
        e.run(now() - 59000, req("start", true))?;
        let listener = UnixListener::bind(&socket)?;
        let path = hosts.clone();
        thread::spawn(move || {
            let _ = serve(
                Engine {
                    hosts: &path,
                    state: &state,
                },
                listener,
            );
        });
        let mut client = UnixStream::connect(socket)?;
        client.write_all(br#"{"action":"read","minutes":1,"strict":false,"sites":[]}"#)?;
        client.shutdown(std::net::Shutdown::Write)?;
        let response: serde_json::Value = serde_json::from_reader(client)?;
        assert_eq!(response["Ok"]["strict"], true);
        for _ in 0..40 {
            if fs::read_to_string(&hosts)? == "original\n" {
                return Ok(());
            }
            thread::sleep(Duration::from_millis(50));
        }
        panic!("session did not expire")
    }
}
