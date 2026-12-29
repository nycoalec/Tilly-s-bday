(function () {
  const countdown = document.querySelector(".countdown");

  function pad(n) {
    return String(n).padStart(2, "0");
  }

  function tick() {
    const target = new Date(countdown.dataset.target);
    const diff = Math.max(0, target.getTime() - Date.now());
    const parts = {
      days: Math.floor(diff / 86400000),
      hours: Math.floor(diff / 3600000) % 24,
      minutes: Math.floor(diff / 60000) % 60,
      seconds: Math.floor(diff / 1000) % 60,
    };
    Object.keys(parts).forEach(function (key) {
      const el = countdown.querySelector('[data-unit="' + key + '"]');
      if (el) el.textContent = pad(parts[key]);
    });
  }

  tick();
  setInterval(tick, 1000);

  function read(obj, path) {
    return path.split(".").reduce(function (value, key) {
      if (value == null) return undefined;
      return value[key];
    }, obj);
  }

  fetch("/api/invitation")
    .then(function (res) { return res.ok ? res.json() : null; })
    .then(function (data) {
      if (!data) return;
      if (data.event && data.event.startsAt) {
        countdown.dataset.target = data.event.startsAt;
      }
      document.querySelectorAll("[data-field]").forEach(function (el) {
        const value = read(data, el.dataset.field);
        if (typeof value === "string") el.textContent = value;
      });
      document.querySelectorAll("[data-field-href]").forEach(function (el) {
        const value = read(data, el.dataset.fieldHref);
        if (typeof value === "string") el.href = value;
      });
      document.querySelectorAll("[data-field-src]").forEach(function (el) {
        const value = read(data, el.dataset.fieldSrc);
        if (typeof value === "string") el.src = value;
      });
      const swatches = document.querySelector("[data-swatches]");
      if (swatches && data.dressCode && data.dressCode.swatches) {
        swatches.innerHTML = data.dressCode.swatches.map(function (hex) {
          return '<span style="background:' + hex + '"></span>';
        }).join("");
      }
    })
    .catch(function () {});

  const form = document.getElementById("rsvp-form");
  const note = document.getElementById("rsvp-note");
  form.addEventListener("submit", function (event) {
    event.preventDefault();
    const choice = form.querySelector('input[name="attending"]:checked');
    const body = {
      name: form.name.value,
      attending: choice ? choice.value : "",
      attending_answer: choice ? choice.parentElement.querySelector("span").textContent : "",
      song: form.song.value,
    };
    note.textContent = "Sending your reply…";
    fetch("/api/rsvp", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    })
      .then(function (res) { return res.json().then(function (data) { return { ok: res.ok, data: data }; }); })
      .then(function (result) {
        if (!result.ok) {
          note.textContent = (result.data && result.data.error) || "Please try again.";
          return;
        }
        form.reset();
        note.textContent = body.attending === "yes"
          ? "We can’t wait to celebrate with you."
          : "Thank you for letting us know.";
      })
      .catch(function () {
        note.textContent = "Open this page with python app.py so your reply can be saved.";
      });
  });

  document.getElementById("download-rsvps").addEventListener("click", function () {
    note.textContent = "Preparing the guest list…";
    fetch("/api/rsvps.pdf")
      .then(function (res) {
        const type = res.headers.get("content-type") || "";
        if (!res.ok || type.indexOf("pdf") === -1) {
          return res.json().then(function (data) {
            throw new Error((data && data.error) || "missing");
          });
        }
        return res.blob();
      })
      .then(function (file) {
        const link = document.createElement("a");
        link.href = URL.createObjectURL(file);
        link.download = "tilly-guest-list.pdf";
        link.click();
        URL.revokeObjectURL(link.href);
        note.textContent = "Downloaded the guest list.";
      })
      .catch(function (err) {
        note.textContent = err && err.message && err.message !== "missing"
          ? err.message
          : "The guest list could not be downloaded.";
      });
  });

  const loader = document.getElementById("loader");
  const started = Date.now();
  const reveals = document.querySelectorAll(".reveal");

  function watchScroll() {
    if (!("IntersectionObserver" in window)) {
      reveals.forEach(function (el) { el.classList.add("in"); });
      return;
    }
    const watcher = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (!entry.isIntersecting) return;
        entry.target.classList.add("in");
        watcher.unobserve(entry.target);
      });
    }, { threshold: 0.18, rootMargin: "0px 0px -6% 0px" });
    reveals.forEach(function (el) { watcher.observe(el); });
  }

  const song = document.getElementById("song");
  const music = document.getElementById("music");
  let wanted = true;
  song.volume = 0.45;

  function setPlaying(on) {
    music.classList.toggle("is-on", on);
    music.setAttribute("aria-pressed", on ? "true" : "false");
    music.setAttribute("aria-label", on ? "Pause the song" : "Play the song");
  }

  function startSong() {
    if (!wanted || !song.paused) return;
    const playing = song.play();
    if (playing && playing.then) {
      playing.then(function () {
        setPlaying(true);
        window.removeEventListener("pointerdown", nudge);
        window.removeEventListener("touchstart", nudge);
        window.removeEventListener("scroll", nudge);
        window.removeEventListener("keydown", nudge);
      }).catch(function () {});
    }
  }

  function nudge(event) {
    if (event && event.target && music.contains(event.target)) return;
    startSong();
  }

  music.addEventListener("click", function () {
    if (song.paused) {
      wanted = true;
      startSong();
    } else {
      wanted = false;
      song.pause();
      setPlaying(false);
    }
  });

  song.autoplay = true;
  startSong();
  song.addEventListener("canplay", startSong);
  window.addEventListener("pointerdown", nudge, { passive: true });
  window.addEventListener("touchstart", nudge, { passive: true });
  window.addEventListener("scroll", nudge, { passive: true });
  window.addEventListener("keydown", nudge);

  function openInvitation() {
    const wait = Math.max(0, 1900 - (Date.now() - started));
    setTimeout(function () {
      loader.classList.add("done");
      loader.setAttribute("aria-hidden", "true");
      document.body.classList.remove("is-loading");
      watchScroll();
      startSong();
    }, wait);
  }

  if (document.readyState === "complete") openInvitation();
  else window.addEventListener("load", openInvitation);
})();
