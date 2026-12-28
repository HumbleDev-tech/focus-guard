use super::*;
use chrono::{Datelike, Duration as Span, Local, NaiveTime, TimeZone};
#[derive(Clone, Serialize, Deserialize)]
pub struct Plan {
    pub enabled: bool,
    pub days: Vec<u8>,
    pub start: String,
    pub finish: String,
    pub strict: bool,
    pub sites: Vec<String>,
    #[serde(default)]
    pub fired: Option<String>,
}
impl Plan {
    pub fn validate(&self) -> Result<()> {
        let (start, end) = self.times()?;
        if start == end
            || self.days.is_empty()
            || self.days.len() > 7
            || self.days.iter().any(|&d| d > 6)
        {
            return Err("Choose days and different start and end times.".into());
        }
        render("", &self.sites)?;
        Ok(())
    }
    fn times(&self) -> Result<(NaiveTime, NaiveTime)> {
        Ok((
            NaiveTime::parse_from_str(&self.start, "%H:%M")?,
            NaiveTime::parse_from_str(&self.finish, "%H:%M")?,
        ))
    }
    pub fn due(&self, now: u64) -> Option<(String, Session)> {
        if !self.enabled {
            return None;
        }
        let (start, end) = self.times().ok()?;
        let today = Local
            .timestamp_millis_opt(now as i64)
            .single()?
            .date_naive();
        for date in [today, today.pred_opt()?] {
            if !self
                .days
                .contains(&(date.weekday().num_days_from_monday() as u8))
                || self.fired.as_ref() == Some(&date.to_string())
            {
                continue;
            }
            let finish = if end < start { date.succ_opt()? } else { date };
            // Move a nonexistent wall time forward across the daylight saving gap.
            let resolve = |t: chrono::NaiveDateTime| {
                (0..=120)
                    .find_map(|m| {
                        Local
                            .from_local_datetime(&(t + Span::minutes(m)))
                            .earliest()
                    })
                    .map(|t| t.timestamp_millis())
            };
            let from = resolve(date.and_time(start))?;
            let until = resolve(finish.and_time(end))?;
            if from <= now as i64 && (now as i64) < until {
                return Some((
                    date.to_string(),
                    Session {
                        scheduled: true,
                        end: until as u64,
                        minutes: ((until - from) / 60000) as u32,
                        strict: self.strict,
                        sites: self.sites.clone(),
                    },
                ));
            }
        }
        None
    }
}
impl Engine<'_> {
    pub fn plan(&self) -> Result<Option<Plan>> {
        match fs::read(self.state.with_file_name("plan.json")) {
            Ok(bytes) => Ok(serde_json::from_slice(&bytes)?),
            Err(e) if e.kind() == io::ErrorKind::NotFound => Ok(None),
            Err(e) => Err(e.into()),
        }
    }
    pub fn store_plan(&self, p: &Plan) -> Result<()> {
        save(
            &self.state.with_file_name("plan.json"),
            &serde_json::to_vec(p)?,
            0o600,
        )
    }
    pub fn dispatch(&self, now: u64, r: Request) -> Result<serde_json::Value> {
        if matches!(
            r.action.as_str(),
            "pauses" | "pause_permanent" | "resume_permanent"
        ) {
            self.run(now, (r.action != "pauses").then_some(r))?;
            return Ok(serde_json::to_value(self.pauses()?)?);
        }
        if r.action == "permanent" || r.action == "set_permanent" {
            if r.action == "set_permanent" {
                self.run(now, Some(r))?;
            } else {
                self.run(now, None)?;
            }
            return Ok(serde_json::to_value(self.permanent()?)?);
        }
        if r.action == "plan" {
            if let Some(mut p) = r.plan {
                p.validate()?;
                let previous = self.plan()?;
                p.fired = previous
                    .filter(|old| old.start == p.start && old.finish == p.finish)
                    .and_then(|old| old.fired);
                self.store_plan(&p)?;
                self.run(now, None)?;
            }
            return Ok(serde_json::to_value(self.plan()?)?);
        }
        Ok(serde_json::to_value(self.run(now, Some(r))?)?)
    }
}
#[test]
fn overnight_and_cancel() -> Result<()> {
    let dir = tempfile::tempdir()?;
    let e = Engine {
        hosts: &dir.path().join("hosts"),
        state: &dir.path().join("session"),
    };
    fs::write(e.hosts, "")?;
    let p = Plan {
        start: "23:00".into(),
        finish: "06:00".into(),
        enabled: true,
        days: vec![0],
        strict: false,
        sites: vec!["example.org".into()],
        fired: None,
    };
    let t = |d, h| {
        Local
            .with_ymd_and_hms(2026, 1, d, h, 0, 0)
            .unwrap()
            .timestamp_millis() as u64
    };
    p.validate()?;
    assert!(p.due(t(5, 22)).is_none());
    assert!(p.due(t(6, 6)).is_none());
    assert!(p.due(t(7, 1)).is_none());
    e.store_plan(&p)?;
    let s = e.run(t(6, 1), None)?.unwrap();
    assert!(s.scheduled);
    assert_eq!(s.end, t(6, 6));
    e.run(
        t(6, 2),
        Some(Request {
            action: "stop".into(),
            sites: vec![],
            minutes: 1,
            strict: false,
            plan: None,
        }),
    )?;
    assert!(e.run(t(6, 3), None)?.is_none());
    assert!(e.run(t(12, 23), None)?.is_some());
    Ok(())
}
