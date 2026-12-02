// Mobile menu, project filter and enquiry form.
(function () {
  // Mobile menu
  var toggle = document.querySelector(".nav-toggle");
  if (toggle) {
    toggle.addEventListener("click", function () {
      var open = document.body.classList.toggle("nav-open");
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
    });
  }

  // Hero slideshow: fades between photos; stays on the first for reduced-motion users
  var deck = document.querySelector(".hero-slides");
  if (deck) {
    var slides = deck.querySelectorAll(".hero-slide");
    var hero = deck.closest(".hero");
    var still = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    var every = parseInt(deck.getAttribute("data-interval"), 10) || 6000;
    var show = function (n) {
      slides.forEach(function (img, k) { img.classList.toggle("is-active", k === n); });
      if (hero) hero.classList.toggle("is-greeting", slides[n].hasAttribute("data-greeting"));
    };
    if (slides.length > 1 && !still) {
      var at = 0;
      slides.forEach(function (img) { img.loading = "eager"; });
      var next = function () {
        // the greeting card stays up a little longer than the photos
        setTimeout(function () {
          if (!document.hidden) { at = (at + 1) % slides.length; show(at); }
          next();
        }, slides[at].hasAttribute("data-greeting") ? every + 3000 : every);
      };
      next();
    } else if (slides.length > 1 && slides[0].hasAttribute("data-greeting")) {
      show(1); // no slideshow (reduced motion): keep the headline readable on a photo
    }
  }

  // Share buttons: use this page's own address (works on the demo and the live site)
  document.querySelectorAll(".share").forEach(function (box) {
    var here = location.href.split("#")[0];
    var title = box.getAttribute("data-share-title") || document.title;
    var u = encodeURIComponent(here), t = encodeURIComponent(title);
    box.querySelectorAll("[data-share]").forEach(function (el) {
      var kind = el.getAttribute("data-share");
      if (kind === "facebook") el.href = "https://www.facebook.com/sharer/sharer.php?u=" + u;
      if (kind === "linkedin") el.href = "https://www.linkedin.com/sharing/share-offsite/?url=" + u;
      if (kind === "copy") el.addEventListener("click", function () {
        var done = function () { el.textContent = "Link copied"; setTimeout(function () { el.textContent = "Copy link"; }, 2000); };
        if (navigator.clipboard) navigator.clipboard.writeText(here).then(done, function () { prompt("Copy this link:", here); });
        else prompt("Copy this link:", here);
      });
    });
  });

  // Project filter
  var chips = document.querySelectorAll(".filters .chip");
  chips.forEach(function (chip) {
    chip.addEventListener("click", function () {
      var f = chip.getAttribute("data-filter");
      chips.forEach(function (c) {
        var on = c === chip;
        c.classList.toggle("is-active", on);
        c.setAttribute("aria-pressed", on ? "true" : "false");
      });
      document.querySelectorAll("#project-grid .project-card").forEach(function (card) {
        card.hidden = !(f === "all" || card.getAttribute("data-sector") === f);
      });
    });
  });

  // Enquiry form
  // data-endpoint is set by build.py from content/settings.json:
  //   a URL   -> posts there (Web3Forms or a handler on RNL's own server)
  //   netlify -> posts to Netlify Forms
  //   empty   -> opens the visitor's email app with the enquiry filled in,
  //              so no enquiry is ever lost.
  var form = document.getElementById("enquiry-form");
  if (!form) return;
  var status = form.querySelector(".form-status");
  var button = form.querySelector('button[type="submit"]');

  function setStatus(msg, kind) {
    status.textContent = msg;
    status.className = "form-status" + (kind ? " " + kind : "");
  }

  form.addEventListener("submit", function (e) {
    e.preventDefault();
    var bad = [];
    form.querySelectorAll("[required]").forEach(function (el) {
      var ok = el.value.trim() !== "" && (el.type !== "email" || /.+@.+\..+/.test(el.value));
      el.classList.toggle("invalid", !ok);
      el.setAttribute("aria-invalid", ok ? "false" : "true");
      if (!ok) bad.push(el);
    });
    if (bad.length) {
      setStatus("Please fill in your name, a valid email and a short message.", "err");
      bad[0].focus();
      return;
    }
    if (form.botcheck && form.botcheck.value) return; // spam trap

    if (form.getAttribute("data-preview") === "1") {
      setStatus("This is the staging site, so enquiries are not sent. On the live site this goes straight to RNL.", "ok");
      return;
    }
    var data = new FormData(form);
    var endpoint = form.getAttribute("data-endpoint");

    if (!endpoint) {
      var body = "Name: " + data.get("name") +
        "\nOrganisation: " + (data.get("organisation") || "-") +
        "\nEmail: " + data.get("email") +
        "\nPhone: " + (data.get("phone") || "-") +
        "\nEnquiry type: " + data.get("enquiry_type") +
        "\n\n" + data.get("message");
      window.location.href = "mailto:" + form.getAttribute("data-mailto") +
        "?subject=" + encodeURIComponent("Website enquiry: " + data.get("enquiry_type")) +
        "&body=" + encodeURIComponent(body);
      setStatus("Your email app should open with your enquiry ready to send.", "ok");
      return;
    }

    button.disabled = true;
    setStatus("Sending…");
    var req = endpoint === "netlify"
      ? fetch("/", { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" }, body: new URLSearchParams(data).toString() })
      : fetch(endpoint, { method: "POST", body: data, headers: { Accept: "application/json" } });
    req
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r; })
      .then(function () {
        form.reset();
        setStatus("Thank you. Your enquiry has been sent and we will reply within two working days.", "ok");
      })
      .catch(function () {
        setStatus("Sorry, something went wrong. Please email " + form.getAttribute("data-mailto") + " or call us.", "err");
      })
      .then(function () { button.disabled = false; });
  });
})();

/* Seasonal greeting popup: shows once per browser session, closes with ×, Esc or a click outside. */
(function () {
  var overlay = document.getElementById("seasonOverlay");
  var closeBtn = document.getElementById("seasonClose");
  if (!overlay || !closeBtn) return;
  var key = overlay.getAttribute("data-key") || "rnlGreeting";
  function close() {
    overlay.classList.remove("is-open");
    document.body.style.overflow = "";
    try { sessionStorage.setItem(key, "1"); } catch (e) {}
  }
  closeBtn.addEventListener("click", close);
  overlay.addEventListener("click", function (e) { if (e.target === overlay) close(); });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && overlay.classList.contains("is-open")) close();
  });
  var seen = false;
  try { seen = sessionStorage.getItem(key) === "1"; } catch (e) {}
  if (!seen) {
    setTimeout(function () {
      overlay.classList.add("is-open");
      document.body.style.overflow = "hidden";
      closeBtn.focus();
    }, 1200);
  }
})();
