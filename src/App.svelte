<script lang="ts">
  import {
    Timer,
    CalendarClock,
    Settings2,
    Lock,
    Unlock,
    Play,
    X,
    Globe,
    Plus,
    Check,
  } from "@lucide/svelte";
  import { invoke, isTauri } from "@tauri-apps/api/core";
  import "./style.css";
  import { translate } from "./i18n";
  import { catalog } from "./catalog";
  let language = $state(localStorage.language === "es" ? "es" : "en");
  const tr = (text: string) => translate(language, text);
  const linux =
    isTauri() &&
    /Linux/.test(navigator.userAgent) &&
    !/Android/.test(navigator.userAgent);
  $effect(() => {
    localStorage.language = language;
    document.documentElement.lang = language;
    if (linux)
      void invoke("set_language", { spanish: language === "es" }).catch(
        console.error,
      );
  });
  type Session = {
    scheduled?: boolean;
    sites?: string[];
    minutes: number;
    end: number;
    strict: boolean;
  };
  const tabs = [
    ["Home", Timer],
    ["Blocks", Globe],
    ["Schedule", CalendarClock],
    ["Settings", Settings2],
  ] as const;
  let tab = $state(0),
    minutes = $state(25),
    strict = $state(false),
    active = $state<Session | null>(null);
  let now = $state(Date.now()),
    busy = $state(false),
    error = $state(""),
    domain = $state(""),
    warning = $state("");
  // Light surfaces need ink tones, while dark surfaces need lighter tints.
  const coast = [
    ["Navy", "#163342", "#93c4df"],
    ["Ivory", "#78591e", "#f2e5be"],
    ["Terracotta", "#a23926", "#ff9579"],
    ["Sea green", "#305f62", "#96c5c1"],
  ];
  const classic = [
    ["Violet", "#6939af", "#c7a6ff"],
    ["Mint", "#12633d", "#91edbc"],
    ["Blue", "#1657ab", "#91c5ff"],
    ["Pink", "#99275d", "#ffa4ce"],
    ["Amber", "#804400", "#ffc577"],
    ["Gray", "#424951", "#dee1e6"],
  ];
  const palette = [["Cabo", "#163342", "#f2e5be"], ...coast, ...classic];
  const saved = localStorage.accent;
  let accent = $state(
    palette.some(([name]) => name === saved) ? saved : "Cabo",
  );
  $effect(() => {
    const [, light, dark] =
      palette.find(([name]) => name === accent) ?? palette[0];
    const root = document.documentElement;
    root.dataset.accent = accent;
    root.style.setProperty(
      "--accent",
      "light-dark(" + light + "," + dark + ")",
    );
    localStorage.accent = accent;
  });
  let theme = $state(localStorage.theme || "System"),
    sites = $state<string[]>(JSON.parse(localStorage.sites || "[]"));
  type Plan = {
    days: number[];
    start: string;
    finish: string;
    enabled: boolean;
    strict: boolean;
    sites: string[];
  };
  let plan = $state<Plan>({
    days: [0, 1, 2, 3, 4],
    start: "09:00",
    finish: "10:00",
    enabled: false,
    strict: false,
    sites: [],
  });
  let saving = $state(false),
    feedback = $state(""),
    alerts = $state(localStorage.alerts !== "off");
  let initialized = false;
  const weekdays = [
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
  ];
  async function schedule(save = false) {
    if (saving) return;
    if (
      save &&
      plan.enabled &&
      plan.strict &&
      !confirm(
        tr(
          "Blocking may start now if the scheduled time has already begun. A strict session cannot be canceled. Continue?",
        ),
      )
    )
      return;
    saving = true;
    try {
      const data = save
        ? {
            ...plan,
            days: plan.days.length ? plan.days : [0, 1, 2, 3, 4],
            start: plan.start || "09:00",
            finish:
              plan.finish && plan.finish !== (plan.start || "09:00")
                ? plan.finish
                : plan.start === "10:00"
                  ? "11:00"
                  : "10:00",
            sites: Array.from(sites),
          }
        : null;
      if (linux) {
        const result = await invoke<Plan | null>("session", {
          action: "plan",
          minutes: 0,
          strict: false,
          sites: [],
          plan: data,
        });
        if (result) plan = result;
        if (save) await session("read");
      } else {
        if (save) localStorage.plan = JSON.stringify(data);
        if (localStorage.plan) plan = JSON.parse(localStorage.plan);
      }
      feedback = save
        ? linux
          ? "Schedule saved."
          : "Preview saved. Blocking remains off."
        : "";
    } catch {
      feedback = "Could not access the schedule. Check the service.";
    } finally {
      saving = false;
    }
  }
  void schedule();
  $effect(() => {
    if (!linux) return;
    const refresh = () => {
      if (!error && !busy) void session("read");
    };
    const id = setInterval(refresh, 15000);
    window.addEventListener("focus", refresh);
    return () => {
      clearInterval(id);
      window.removeEventListener("focus", refresh);
    };
  });
  let left = $derived(
    active ? Math.max(0, Math.ceil((active.end - now) / 1000)) : minutes * 60,
  );
  let locked = $derived(!!active?.strict);
  $effect(() => {
    localStorage.theme = theme;
    document.documentElement.dataset.theme = theme;
  });
  $effect(() => {
    if (!active?.scheduled) localStorage.sites = JSON.stringify(sites);
  });
  $effect(() => {
    if (!active && enabledCount === permanent.length) return;
    const tick = () => {
      now = Date.now();
      if (active && active.end <= now && !error) void session("read");
    };
    const id = setInterval(tick, 1000);
    document.addEventListener("visibilitychange", tick);
    return () => {
      clearInterval(id);
      document.removeEventListener("visibilitychange", tick);
    };
  });
  async function session(action: string, list = sites) {
    if (busy) return;
    if (
      action === "start" &&
      strict &&
      !confirm(
        language === "en"
          ? "You won’t be able to cancel the timer or edit sites for " +
              minutes +
              " minutes. Start?"
          : "Durante " +
              minutes +
              " minutos no podrás cancelar el temporizador ni editar la lista. ¿Iniciar?",
      )
    )
      return;
    busy = true;
    try {
      const previous = active;
      now = Date.now();
      if (isTauri())
        active = await invoke<Session | null>("session", {
          action,
          sites: Array.from(list),
          minutes,
          strict,
        });
      else {
        const old = JSON.parse(localStorage.timer || "null");
        active =
          action === "read"
            ? old?.end > now
              ? old
              : null
            : action === "start"
              ? { minutes, strict, end: now + minutes * 60000 }
              : null;
        localStorage.timer = JSON.stringify(active);
      }
      if (linux && alerts && initialized && previous?.end !== active?.end)
        void invoke("notify", {
          started: !!active,
          spanish: language === "es",
        });
      initialized = true;
      if (previous?.scheduled && !active?.scheduled)
        sites = JSON.parse(localStorage.sites || "[]");
      if (active?.sites) sites = active.sites;
      if (active && !active.scheduled) {
        minutes = active.minutes;
        strict = active.strict;
      }
      error = "";
    } catch (reason) {
      error =
        typeof reason === "string"
          ? reason
          : "Could not save or restore the session.";
    } finally {
      busy = false;
    }
  }
  session("read");
  let indefinite = $state(false),
    permanent = $state<string[]>([]),
    pending = $state(false),
    permanentError = $state(""),
    picker = $state<HTMLDialogElement>();
  const selected = $derived(indefinite ? permanent : sites);
  const matches = $derived(
    catalog
      .map((group) => ({
        ...group,
        domains: group.domains.filter(
          (d) =>
            d.includes(domain.trim().toLowerCase()) ||
            tr(group.category)
              .toLowerCase()
              .includes(domain.trim().toLowerCase()),
        ),
      }))
      .filter((group) => group.domains.length),
  );
  let pauses = $state<Record<string, number>>({});
  const rows = $derived(selected.map(site => {
    const remaining = indefinite && pauses[site] > now
      ? Math.ceil((pauses[site] - now) / 1000) : 0;
    return { site, remaining, pauseLabel: remaining ? tr("Resume") : tr("Pause 30 min") };
  }));
  const enabledCount = $derived(
    permanent.filter((site) => !(pauses[site] > now)).length,
  );
  async function syncPermanent(list?: string[], site?: string) {
    if (pending) return;
    pending = true;
    try {
      now = Date.now();
      const resume = site && pauses[site] > now;
      if (linux) {
        if (!site)
          permanent = await invoke<string[]>("session", {
            action: list ? "set_permanent" : "permanent",
            sites: list ?? [],
            minutes: 0,
            strict: false,
          });
        pauses = await invoke<Record<string, number>>("session", {
          action: site
            ? resume
              ? "resume_permanent"
              : "pause_permanent"
            : "pauses",
          sites: site ? [site] : [],
          minutes: 0,
          strict: false,
        });
      } else {
        if (list) localStorage.permanent = JSON.stringify(list);
        permanent = JSON.parse(localStorage.permanent || "[]");
        pauses = JSON.parse(localStorage.pauses || "{}");
        for (const host of Object.keys(pauses)) {
          if (!permanent.includes(host) || pauses[host] <= now)
            delete pauses[host];
        }
        if (site) {
          if (resume) delete pauses[site];
          else pauses[site] = now + 30 * 60_000;
        }
        localStorage.pauses = JSON.stringify(pauses);
      }
      permanentError = "";
    } catch {
      permanentError = "Could not verify the Always list.";
    } finally {
      pending = false;
    }
  }
  void syncPermanent();
  async function pick(host: string) {
    if (selected.includes(host) || busy || pending || locked) return;
    await changeSites([...selected, host]);
    if (selected.includes(host)) picker?.close();
  }
  function toggleDomain(host: string) {
    changeSites(
      selected.includes(host)
        ? selected.filter((site) => site !== host)
        : [...selected, host],
    );
  }
  async function changeSites(list: string[]) {
    if (locked || busy || pending) return;
    if (list.length > 256) {
      warning = "You can add up to 256 sites.";
      return;
    }
    warning = "";
    if (indefinite) {
      if (!permanentError) await syncPermanent(list);
    } else if (linux && active) await session("edit", list);
    else sites = list;
  }
  function add(e: SubmitEvent) {
    e.preventDefault();
    if (locked) return;
    try {
      const url = new URL(
        domain.includes("://") ? domain : "https://" + domain.trim(),
      );
      const host = url.hostname.replace(/^www\./, "").replace(/\.$/, "");
      if (
        !["http:", "https:"].includes(url.protocol) ||
        url.username ||
        url.password ||
        host.length > 253 ||
        !host.includes(".") ||
        /[.][0-9]+$/.test(host) ||
        host
          .split(".")
          .some((s) => !/^([a-z0-9]|[a-z0-9][a-z0-9-]{0,61}[a-z0-9])$/.test(s))
      )
        throw Error();
      if (selected.includes(host)) {
        warning = "Already on your list.";
        return;
      }
      void pick(host);
    } catch {
      warning = "Enter a valid domain, such as example.com.";
    }
  }
</script>

<nav aria-label={tr("Main navigation")}>
  {#each tabs as [label, Icon], i}<button
      aria-current={tab === i ? "page" : undefined}
      onclick={() => {
        tab = i;
        window.scrollTo(0, 0);
      }}
    >
      <Icon size={21} />{tr(label)}
    </button>{/each}
</nav>
<main>
  {#if error}<button onclick={() => session("read")}>
      {tr(error)}
      {tr("Retry")}
    </button>{/if}
  {#if tab === 0}
    <section class={["focus", { running: !!active }]} aria-label={tr("Focus")}>
      <div class="dial">
        <svg viewBox="0 0 240 240" aria-hidden="true">
          <circle
            class="ticks"
            cx="120"
            cy="120"
            r="102"
            pathLength="60"
            stroke-dasharray="0.12 0.88"
            stroke="var(--muted)"
          />
          <circle cx="120" cy="120" r="112" stroke="var(--line)" /><circle
            cx="120"
            cy="120"
            r="112"
            stroke="var(--accent)"
            pathLength="100"
            stroke-dasharray="{(left / ((active?.minutes ?? minutes) * 60)) *
              100} 100"
            transform="rotate(-90 120 120)"
          />
          {#if accent === "Cabo"}
            <circle
              class="beacon"
              cx="120"
              cy="8"
              r="4"
              transform={"rotate(" +
                (360 * left) / ((active?.minutes ?? minutes) * 60) +
                " 120 120)"}
            />
          {/if}
        </svg>
        <small>
          {active?.scheduled
            ? tr("SCHEDULED")
            : active
              ? tr("IN PROGRESS")
              : tr("FOCUS TIME")}
        </small>
        <strong class={["digits", { long: left >= 6000 }]}>
          {String(Math.floor(left / 60)).padStart(2, "0")}:{String(
            left % 60,
          ).padStart(2, "0")}
        </strong>
        <span>{(active?.strict ?? strict) ? tr("Strict") : "Flexible"}</span>
      </div>
      <div class="controls">
        {#if !active}
          <h1>{tr("Focus")}</h1>
          <h2>{tr("Duration")}</h2>
          <div class="pair durations">
            {#each [15, 25, 50] as m}<button
                aria-pressed={minutes === m}
                onclick={() => (minutes = m)}
              >
                {m} min
              </button>{/each}
          </div>
          <h2>{tr("Blocking mode")}</h2>
          <div class="pair">
            <button aria-pressed={!strict} onclick={() => (strict = false)}>
              <Unlock size={17} /> Flexible
            </button><button
              aria-pressed={strict}
              onclick={() => (strict = true)}
            >
              <Lock size={17} />
              {tr("Strict")}
            </button>
          </div>
        {/if}
        {#if locked}<span class="strict-status">
            <Lock size={16} />{tr("Strict session")}
          </span>{:else}<button
            class={["primary", { finish: Boolean(active) }]}
            disabled={locked || busy || !!error}
            onclick={() => session(active ? "stop" : "start")}
          >
            {#if !active}<Play size={18} fill="currentColor" />{tr(
                "Start session",
              )}{:else}{tr("End session")}{/if}
          </button>{/if}
        <p>
          {!linux
            ? tr("Preview · Timer only")
            : error
              ? tr("Status unavailable")
              : !sites.length
                ? tr("No sites selected · Timer only")
                : active
                  ? tr("Blocked sites") + " · " + sites.length
                  : tr("Selected sites") + " · " + sites.length}
        </p>
        {#if linux && permanentError}<p>
            {tr(permanentError)}
          </p>{:else if linux && permanent.length}<p>
            {tr("Always blocked")} · {enabledCount}
          </p>{/if}
      </div>
    </section>
  {:else if tab === 1}
    <div class="blocks">
      <h1>{tr("Blocks")}</h1>
      <div class="pair" role="group" aria-label={tr("When to block")}>
        {#each ["In session", "Always"] as label, i}
          <button
            aria-label={tr(label)}
            aria-pressed={indefinite === Boolean(i)}
            onclick={() => (indefinite = Boolean(i))}
          >
            {tr(label)}<span class="count">
              {i ? permanent.length : sites.length}
            </span>
          </button>
        {/each}
      </div>
      <p>
        {indefinite
          ? tr(
              "Sites stay blocked until you remove them, even after a restart.",
            )
          : tr("Sites are blocked only during a session.")}
      </p>
      {#if indefinite && permanentError}
        <button onclick={() => syncPermanent()}>
          {tr(permanentError)}
          {tr("Retry")}
        </button>
      {:else}
        {#if !locked}
          <button
            class="primary"
            disabled={pending || busy || !!error}
            onclick={() => {
              domain = "";
              warning = "";
              picker?.showModal();
              picker?.querySelector("input")?.focus();
            }}
          >
            <Plus size={19} />{tr("Add site")}
          </button>
        {:else}
          <p>{tr("You can edit this list when the strict session ends.")}</p>
        {/if}
        {#each rows as {site, remaining, pauseLabel}}
          <div class="row">
            <Globe size={18} /><span class="flex-1 break-all">
              {site}
              {#if remaining > 0}
                <span class="overlap">
                  {tr("Paused")} · {Math.floor(remaining / 60)}:{String(
                    remaining % 60,
                  ).padStart(2, "0")}
                </span>
              {/if}
              {#if (indefinite ? sites : permanent).includes(site)}<span
                  class="overlap"
                >
                  {indefinite
                    ? tr("Also blocked during sessions")
                    : tr("Also on the Always list")}
                </span>{/if}
            </span>
            {#if indefinite && !locked}
              <button
                class="remove"
                aria-label={pauseLabel + " " + site}
                disabled={pending || busy || !!error}
                onclick={() => syncPermanent(undefined, site)}
              >
                {pauseLabel}
              </button>
            {/if}
            {#if !locked}<button
                class="remove"
                aria-label={tr("Remove") + " " + site}
                disabled={pending || busy || !!error}
                onclick={() => toggleDomain(site)}
              >
                {tr("Remove")}
              </button>{/if}
          </div>
        {:else}
          <p class="empty">{tr("No sites on this list yet.")}</p>
        {/each}
      {/if}
      {#if !linux}<p class="demo">
          {tr("Preview only · No network blocking")}
        </p>{/if}
      <dialog bind:this={picker} aria-labelledby="picker-title">
        <div class="picker-head">
          <div class="flex items-center justify-between">
            <h2 id="picker-title">
              {indefinite ? tr("Always block") : tr("Add to session")}
            </h2>
            <button aria-label={tr("Close")} onclick={() => picker?.close()}>
              <X size={20} />
            </button>
          </div>
          <form onsubmit={add}>
            <input
              aria-label={tr("Search or enter domain")}
              placeholder={tr("Search or enter a domain")}
              type="search"
              bind:value={domain}
              oninput={() => (warning = "")}
              required
            />
            {#if domain.includes(".") && !catalog.some( (g) => g.domains.includes(domain
                      .trim()
                      .toLowerCase()) )}
              <button
                class="choice"
                aria-label={tr("Add domain")}
                disabled={pending || busy || locked || !!error}
              >
                <span class="break-all">{domain}</span><Plus size={19} />
              </button>
            {/if}
          </form>
          {#if warning || permanentError || error || locked}<p role="alert">
              {tr(
                warning ||
                  permanentError ||
                  error ||
                  "Strict session in progress",
              )}
            </p>{/if}
        </div>
        <div class="results">
          {#each matches as group}
            <h3>{tr(group.category)}</h3>
            {#each group.domains as host}
              <button
                class="choice"
                disabled={selected.includes(host) ||
                  busy ||
                  pending ||
                  locked ||
                  !!error}
                onclick={() => pick(host)}
              >
                {host}{#if selected.includes(host)}<Check
                    size={18}
                  />{:else}<Plus size={18} />{/if}
              </button>
            {/each}
          {:else}
            {#if !domain.includes(".")}<p>
                {tr("Enter a full domain, such as example.com.")}
              </p>{/if}
          {/each}
        </div>
      </dialog>
    </div>
  {:else if tab === 2}
    <h1>{tr("Schedule")}</h1>
    <p>
      {linux
        ? tr("Repeat a session weekly using your device’s local time.")
        : tr("Preview only. Automatic scheduling requires the Linux service.")}
    </p>
    <form
      onsubmit={(e) => {
        e.preventDefault();
        void schedule(true);
      }}
      oninput={() => (feedback = "")}
    >
      <fieldset disabled={saving} class="grid gap-5">
        <label class="option">
          {tr("Enable schedule")}<input
            type="checkbox"
            bind:checked={plan.enabled}
          />
        </label>
        {#if plan.enabled}<div class="grid grid-cols-7 gap-1">
            {#each weekdays as day, i}
              <button
                type="button"
                class="day"
                aria-label={tr(day)}
                aria-pressed={plan.days.includes(i)}
                onclick={() => {
                  feedback = "";
                  plan.days = plan.days.includes(i)
                    ? plan.days.filter((d) => d !== i)
                    : [...plan.days, i];
                }}
              >
                {(language === "es" ? "LMXJVSD" : "MTWTFSS")[i]}
              </button>
            {/each}
          </div>
          <div class="grid grid-cols-2 gap-3">
            <label>
              {tr("From")}<input
                class="block w-full mt-2"
                type="time"
                required
                bind:value={plan.start}
              />
            </label>
            <label>
              {tr("Until")}<input
                class="block w-full mt-2"
                type="time"
                required
                bind:value={plan.finish}
              />
            </label>
          </div>
          {#if !plan.days.length}{tr(
              "Choose a day.",
            )}{:else if plan.start === plan.finish}{tr(
              "Choose different start and end times.",
            )}{:else if plan.finish < plan.start}{tr("Ends the next day.")}{/if}
          <label class="option">
            {tr("Strict mode")}<input
              type="checkbox"
              bind:checked={plan.strict}
            />
          </label>
          <small>
            {language === "es"
              ? "Al guardar se copian los sitios actuales (" +
                sites.length +
                "). Los cambios no interrumpen una sesión en curso."
              : "Saving copies the current site list (" +
                sites.length +
                "). Changes do not interrupt an active session."}
          </small>{/if}
        <button
          class="primary"
          disabled={busy ||
            (plan.enabled && (!plan.days.length || plan.start === plan.finish))}
        >
          {tr("Save schedule")}
        </button>
      </fieldset>
    </form>
    <p role="status">{tr(feedback)}</p>
    {#if plan.enabled && plan.sites.length}<details>
        <summary>
          {tr("Saved sites")} ({plan.sites.length})
        </summary>{#each plan.sites as name}<div class="break-all">
            {name}
          </div>{/each}
      </details>{/if}
  {:else}
    <h1>{tr("Settings")}</h1>
    <h2>{tr("Language")}</h2>
    <div class="pair" role="group" aria-label={tr("Language")}>
      {#each [["en", "English"], ["es", "Español"]] as [code, labelText]}
        <button
          lang={code}
          aria-pressed={language === code}
          onclick={() => {
            language = code;
          }}
        >
          {labelText}
        </button>
      {/each}
    </div>
    {#if linux}<label class="option mt-5">
        {tr("Session start and end notifications")}<input
          type="checkbox"
          bind:checked={alerts}
          onchange={(e) =>
            (localStorage.alerts = e.currentTarget.checked ? "on" : "off")}
        />
      </label>
      <p>
        {tr(
          "Closing the window keeps Cabo in the system tray. Quitting from the tray keeps blocking active without notifications.",
        )}
      </p>{/if}
    <h2>{tr("Appearance")}</h2>
    <div class="grid grid-cols-2 gap-3">
      {#each ["System", "Light", "Dark", "True Black"] as t}<button
          aria-pressed={theme === t}
          onclick={() => (theme = t)}
        >
          {tr(t)}
        </button>{/each}
    </div>
    {#if theme === "True Black"}<p>
        {tr("Pure black for OLED and AMOLED displays.")}
      </p>{/if}
    <h2>{tr("Accent color")}</h2>
    <button
      class="cabo-preset"
      aria-label="Cabo"
      aria-pressed={accent === "Cabo"}
      onclick={() => (accent = "Cabo")}
    >
      <img src="/icon.svg" alt="" width="44" height="44" />
      <span>Cabo</span>
      <span class="sample" aria-hidden="true">
        {#each ["#163342", "#f2e5be", "#c64d35", "#749698"] as color}<i
            style:background={color}
          ></i>{/each}
      </span>
      {#if accent === "Cabo"}<Check size={20} />{/if}
    </button>
    {#each [coast, classic] as group}
      <div class={["swatches", { coast: group === coast }]}>
        {#each group as [name, light, dark]}
          <button
            aria-label={tr(name)}
            title={tr(name)}
            aria-pressed={accent === name}
            style:--swatch={"light-dark(" + light + "," + dark + ")"}
            onclick={() => (accent = name)}
          >
            <span>
              {#if accent === name}<Check size={19} strokeWidth={3} />{/if}
            </span>
            {#if group === coast}<small>{tr(name)}</small>{/if}
          </button>
        {/each}
      </div>
    {/each}
    <p aria-live="polite">{tr(accent)}</p>
  {/if}
</main>
