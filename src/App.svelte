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
  import { catalog } from "./catalog";
  const linux =
    isTauri() &&
    /Linux/.test(navigator.userAgent) &&
    !/Android/.test(navigator.userAgent);
  type Session = {
    scheduled?: boolean;
    sites?: string[];
    minutes: number;
    end: number;
    strict: boolean;
  };
  const tabs = [
    ["Inicio", Timer],
    ["Bloqueos", Globe],
    ["Horarios", CalendarClock],
    ["Ajustes", Settings2],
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
    ["Marino", "#163342", "#93c4df"],
    ["Marfil", "#78591e", "#f2e5be"],
    ["Teja", "#a23926", "#ff9579"],
    ["Verde mar", "#305f62", "#96c5c1"],
  ];
  const classic = [
    ["Violeta", "#6939af", "#c7a6ff"],
    ["Menta", "#12633d", "#91edbc"],
    ["Azul", "#1657ab", "#91c5ff"],
    ["Rosa", "#99275d", "#ffa4ce"],
    ["Ámbar", "#804400", "#ffc577"],
    ["Gris", "#424951", "#dee1e6"],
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
  let theme = $state(localStorage.theme || "Sistema"),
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
    "Lunes",
    "Martes",
    "Miércoles",
    "Jueves",
    "Viernes",
    "Sábado",
    "Domingo",
  ];
  async function schedule(save = false) {
    if (saving) return;
    if (
      save &&
      plan.enabled &&
      plan.strict &&
      !confirm(
        "Si estás dentro del horario, el bloqueo puede comenzar ahora. Una sesión estricta no se puede cancelar. ¿Continuar?",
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
          ? "Horario guardado."
          : "Vista previa guardada sin activar bloqueos."
        : "";
    } catch {
      feedback = "No se pudo acceder al horario. Comprueba el servicio.";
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
    if (!active) return;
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
        "Durante " +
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
        void invoke("notify", { started: !!active });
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
          : "No se pudo guardar o recuperar la sesión.";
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
            group.category.toLowerCase().includes(domain.trim().toLowerCase()),
        ),
      }))
      .filter((group) => group.domains.length),
  );
  async function syncPermanent(list?: string[]) {
    if (pending) return;
    pending = true;
    try {
      if (linux) {
        permanent = await invoke<string[]>("session", {
          action: list ? "set_permanent" : "permanent",
          sites: list ?? [],
          minutes: 0,
          strict: false,
        });
      } else {
        if (list) localStorage.permanent = JSON.stringify(list);
        permanent = JSON.parse(localStorage.permanent || "[]");
      }
      permanentError = "";
    } catch {
      permanentError = "No se pudo verificar el bloqueo indefinido.";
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
      warning = "Máximo 256 sitios.";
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
        warning = "Ya está en tu lista.";
        return;
      }
      void pick(host);
    } catch {
      warning = "Escribe un dominio válido, como ejemplo.com.";
    }
  }
</script>

<nav aria-label="Navegación principal">
  {#each tabs as [label, Icon], i}<button
      aria-current={tab === i ? "page" : undefined}
      onclick={() => {
        tab = i;
        window.scrollTo(0, 0);
      }}
    >
      <Icon size={21} />{label}
    </button>{/each}
</nav>
<main>
  {#if error}<button onclick={() => session("read")}>
      {error} Reintentar
    </button>{/if}
  {#if tab === 0}
    <section
      class={["focus", { running: !!active }]}
      aria-label="Concentración"
    >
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
            ? "PROGRAMADA"
            : active
              ? "EN CURSO"
              : "TIEMPO DE ENFOQUE"}
        </small>
        <strong class={["digits", { long: left >= 6000 }]}>
          {String(Math.floor(left / 60)).padStart(2, "0")}:{String(
            left % 60,
          ).padStart(2, "0")}
        </strong>
        <span>{(active?.strict ?? strict) ? "Estricto" : "Flexible"}</span>
      </div>
      <div class="controls">
        {#if !active}
          <h1>Concentración</h1>
          <h2>Duración</h2>
          <div class="pair durations">
            {#each [15, 25, 50] as m}<button
                aria-pressed={minutes === m}
                onclick={() => (minutes = m)}
              >
                {m} min
              </button>{/each}
          </div>
          <h2>Modo de bloqueo</h2>
          <div class="pair">
            <button aria-pressed={!strict} onclick={() => (strict = false)}>
              <Unlock size={17} /> Flexible
            </button><button
              aria-pressed={strict}
              onclick={() => (strict = true)}
            >
              <Lock size={17} /> Estricto
            </button>
          </div>
        {/if}
        {#if locked}<span class="strict-status">
            <Lock size={16} />Sesión estricta
          </span>{:else}<button
            class={["primary", { finish: Boolean(active) }]}
            disabled={locked || busy || !!error}
            onclick={() => session(active ? "stop" : "start")}
          >
            {#if !active}<Play size={18} fill="currentColor" />Iniciar sesión{:else}Finalizar
              sesión{/if}
          </button>{/if}
        <p>
          {!linux
            ? "Vista previa · Solo temporizador"
            : error
              ? "Estado sin verificar"
              : !sites.length
                ? "Sin sitios · Solo temporizador"
                : active
                  ? "Bloqueo activo · " + sites.length + " sitios"
                  : "Sitios seleccionados · " + sites.length}
        </p>
        {#if linux && permanentError}<p>
            {permanentError}
          </p>{:else if linux && permanent.length}<p>
            Bloqueo indefinido · {permanent.length}
          </p>{/if}
      </div>
    </section>
  {:else if tab === 1}
    <div class="blocks">
      <h1>Bloqueos</h1>
      <div class="pair" role="group" aria-label="Cuándo bloquear">
        {#each ["Por sesión", "Siempre"] as label, i}
          <button
            aria-label={label}
            aria-pressed={indefinite === Boolean(i)}
            onclick={() => (indefinite = Boolean(i))}
          >
            {label}<span class="count">
              {i ? permanent.length : sites.length}
            </span>
          </button>
        {/each}
      </div>
      <p>
        {indefinite
          ? "Se bloquean hasta que los quites, incluso al reiniciar."
          : "Solo se bloquean mientras dura la sesión."}
      </p>
      {#if indefinite && permanentError}
        <button onclick={() => syncPermanent()}>
          {permanentError} Reintentar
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
            <Plus size={19} />Añadir sitio
          </button>
        {:else}
          <p>Podrás editar la lista al terminar la sesión estricta.</p>
        {/if}
        {#each selected as site}
          <div class="row">
            <Globe size={18} /><span class="flex-1 break-all">
              {site}
              {#if (indefinite ? sites : permanent).includes(site)}<span
                  class="overlap"
                >
                  {indefinite ? "También en sesiones" : "También en Siempre"}
                </span>{/if}
            </span>
            {#if !locked}<button
                class="remove"
                aria-label={"Quitar " + site}
                disabled={pending || busy || !!error}
                onclick={() => toggleDomain(site)}
              >
                Quitar
              </button>{/if}
          </div>
        {:else}
          <p class="empty">Aún no hay sitios en esta lista.</p>
        {/each}
      {/if}
      {#if !linux}<p class="demo">Vista previa sin bloqueo de red</p>{/if}
      <dialog bind:this={picker} aria-labelledby="picker-title">
        <div class="picker-head">
          <div class="flex items-center justify-between">
            <h2 id="picker-title">
              {indefinite ? "Bloquear siempre" : "Añadir a la sesión"}
            </h2>
            <button aria-label="Cerrar" onclick={() => picker?.close()}>
              <X size={20} />
            </button>
          </div>
          <form onsubmit={add}>
            <input
              aria-label="Buscar o escribir dominio"
              placeholder="Buscar o escribir un dominio"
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
                aria-label="Añadir dominio"
                disabled={pending || busy || locked || !!error}
              >
                <span class="break-all">{domain}</span><Plus size={19} />
              </button>
            {/if}
          </form>
          {#if warning || permanentError || error || locked}<p role="alert">
              {warning || permanentError || error || "Sesión estricta en curso"}
            </p>{/if}
        </div>
        <div class="results">
          {#each matches as group}
            <h3>{group.category}</h3>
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
                Escribe el dominio completo, por ejemplo, ejemplo.com.
              </p>{/if}
          {/each}
        </div>
      </dialog>
    </div>
  {:else if tab === 2}
    <h1>Horarios</h1>
    <p>
      {linux
        ? "Repite una sesión cada semana según la hora local del equipo."
        : "Vista previa. La programación automática requiere el servicio de Linux."}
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
          Activar horario<input type="checkbox" bind:checked={plan.enabled} />
        </label>
        {#if plan.enabled}<div class="grid grid-cols-7 gap-1">
            {#each weekdays as day, i}
              <button
                type="button"
                class="day"
                aria-label={day}
                aria-pressed={plan.days.includes(i)}
                onclick={() => {
                  feedback = "";
                  plan.days = plan.days.includes(i)
                    ? plan.days.filter((d) => d !== i)
                    : [...plan.days, i];
                }}
              >
                {["L", "M", "X", "J", "V", "S", "D"][i]}
              </button>
            {/each}
          </div>
          <div class="grid grid-cols-2 gap-3">
            <label>
              Desde<input
                class="block w-full mt-2"
                type="time"
                required
                bind:value={plan.start}
              />
            </label>
            <label>
              Hasta<input
                class="block w-full mt-2"
                type="time"
                required
                bind:value={plan.finish}
              />
            </label>
          </div>
          {#if !plan.days.length}Selecciona un día.{:else if plan.start === plan.finish}Elige
            horas diferentes.{:else if plan.finish < plan.start}Termina al día
            siguiente.{/if}
          <label class="option">
            Modo estricto<input type="checkbox" bind:checked={plan.strict} />
          </label>
          <small>
            Al guardar se copian los sitios actuales ({sites.length}). Los
            cambios no interrumpen una sesión en curso.
          </small>{/if}
        <button
          class="primary"
          disabled={busy ||
            (plan.enabled && (!plan.days.length || plan.start === plan.finish))}
        >
          Guardar horario
        </button>
      </fieldset>
    </form>
    <p role="status">{feedback}</p>
    {#if plan.enabled && plan.sites.length}<details>
        <summary>
          Sitios guardados ({plan.sites.length})
        </summary>{#each plan.sites as name}<div class="break-all">
            {name}
          </div>{/each}
      </details>{/if}
  {:else}
    <h1>Ajustes</h1>
    {#if linux}<label class="option mt-5">
        Avisos de inicio y fin<input
          type="checkbox"
          bind:checked={alerts}
          onchange={(e) =>
            (localStorage.alerts = e.currentTarget.checked ? "on" : "off")}
        />
      </label>
      <p>
        Al cerrar la ventana, Focus Guard sigue en la bandeja. Si sales desde la
        bandeja, los bloqueos continúan sin avisos.
      </p>{/if}
    <h2>Apariencia</h2>
    <div class="grid grid-cols-2 gap-3">
      {#each ["Sistema", "Claro", "Oscuro", "True Black"] as t}<button
          aria-pressed={theme === t}
          onclick={() => (theme = t)}
        >
          {t}
        </button>{/each}
    </div>
    {#if theme === "True Black"}<p>
        Negro puro para pantallas OLED y AMOLED.
      </p>{/if}
    <h2>Color de acento</h2>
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
            aria-label={name}
            title={name}
            aria-pressed={accent === name}
            style:--swatch={"light-dark(" + light + "," + dark + ")"}
            onclick={() => (accent = name)}
          >
            <span>
              {#if accent === name}<Check size={19} strokeWidth={3} />{/if}
            </span>
            {#if group === coast}<small>{name}</small>{/if}
          </button>
        {/each}
      </div>
    {/each}
    <p aria-live="polite">{accent}</p>
  {/if}
</main>
