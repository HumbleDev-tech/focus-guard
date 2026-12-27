<script lang="ts">
  import {
    Timer,
    Shield,
    CalendarClock,
    Settings2,
    Lock,
    Unlock,
    Play,
    Trash2,
    Globe,
    Plus,
  } from "@lucide/svelte";
  import { invoke, isTauri } from "@tauri-apps/api/core";
  import "./style.css";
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
    ["Bloqueos", Shield],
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
      const data = save ? { ...plan, sites: Array.from(sites) } : null;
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
  function changeSites(list: string[]) {
    if (locked || busy) return;
    if (list.length > 256) {
      warning = "Máximo 256 sitios.";
      return;
    }
    if (linux && active) void session("edit", list);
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
      if (sites.includes(host)) {
        warning = "Ya está en tu lista.";
        return;
      }
      changeSites([...sites, host]);
      domain = "";
      warning = "";
    } catch {
      warning = "Escribe un dominio válido, como ejemplo.com.";
    }
  }
</script>

<header class="flex items-center gap-3">
  <img src="/icon.svg" width="34" alt="" />Focus Guard
</header>
<nav>
  {#each tabs as [label, Icon], i}<button
      aria-current={tab === i ? "page" : undefined}
      onclick={() => (tab = i)}
    >
      <Icon size={21} />{label}
    </button>{/each}
</nav>
<main>
  {#if error}<button onclick={() => session("read")}>
      {error} Reintentar
    </button>{/if}
  {#if tab === 0}
    <section class="flex flex-col items-center gap-5">
      <h1>Concentración</h1>
      <div class="dial">
        <svg viewBox="0 0 240 240" aria-hidden="true">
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
        </svg>
        <small>
          {active?.scheduled ? "PROGRAMADA" : active ? "EN CURSO" : "DURACIÓN"}
        </small>
        <strong>
          {String(Math.floor(left / 60)).padStart(2, "0")}:{String(
            left % 60,
          ).padStart(2, "0")}
        </strong>
        <span>{(active?.strict ?? strict) ? "Estricto" : "Flexible"}</span>
      </div>
      {#if !active}
        <div class="flex gap-2">
          {#each [15, 25, 50] as m}<button
              aria-pressed={minutes === m}
              onclick={() => (minutes = m)}
            >
              {m} min
            </button>{/each}
        </div>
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
      <button
        class="primary"
        disabled={locked || busy || !!error}
        onclick={() => session(active ? "stop" : "start")}
      >
        {#if !active}<Play size={18} fill="currentColor" />Iniciar sesión{:else if locked}Sesión
          estricta{:else}Finalizar sesión{/if}
      </button>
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
    </section>
  {:else if tab === 1}
    <h1>Bloqueos</h1>
    <p>
      {linux
        ? "Durante la sesión se bloquean estos dominios y variantes habituales en todo el equipo."
        : "Prepara tu lista de sitios. El bloqueo de red aún no está activo."}
    </p>
    <form class="flex gap-2" onsubmit={add}>
      <input
        class="flex-1 min-w-0"
        aria-label="Dominio"
        placeholder="ejemplo.com"
        bind:value={domain}
        disabled={locked || busy || (!!error && !!active)}
        required
      /><button
        aria-label="Agregar"
        disabled={locked || busy || (!!error && !!active)}
      >
        <Plus />
      </button>
    </form>
    {#if warning}<p role="alert">{warning}</p>{/if}
    {#each sites as site, i}<div class="row">
        <Globe size={18} /><span class="flex-1 break-all">{site}</span><button
          aria-label={"Eliminar " + site}
          disabled={locked || busy || (!!error && !!active)}
          onclick={() => changeSites(sites.filter((_, j) => j !== i))}
        >
          <Trash2 size={17} />
        </button>
      </div>{/each}
    <h2>Aplicaciones Android</h2>
    <p>
      La selección de aplicaciones estará disponible cuando se integre el
      servicio de Android.
    </p>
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
        <div class="grid grid-cols-7 gap-1">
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
          Al guardar se copian los sitios actuales ({sites.length}). Los cambios
          no interrumpen una sesión en curso.
        </small>
        <button
          class="primary"
          disabled={!plan.days.length || plan.start === plan.finish || busy}
        >
          Guardar horario
        </button>
      </fieldset>
    </form>
    <p role="status">{feedback}</p>
    {#if plan.sites.length}<details>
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
    <p>True Black usa negro puro para pantallas OLED y AMOLED.</p>
  {/if}
</main>
