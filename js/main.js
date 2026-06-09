(function () {
  "use strict";

  var navToggle = document.querySelector(".nav__toggle");
  var navMenu = document.querySelector(".nav__menu");
  var navLinks = document.querySelectorAll(".nav__link");
  var form = document.getElementById("early-access-form");
  var emailInput = document.getElementById("email");
  var formMessage = document.getElementById("form-message");

  function closeNav() {
    if (!navToggle || !navMenu) return;
    navToggle.setAttribute("aria-expanded", "false");
    navToggle.setAttribute("aria-label", "Open menu");
    navMenu.classList.remove("is-open");
  }

  function openNav() {
    if (!navToggle || !navMenu) return;
    navToggle.setAttribute("aria-expanded", "true");
    navToggle.setAttribute("aria-label", "Close menu");
    navMenu.classList.add("is-open");
  }

  if (navToggle && navMenu) {
    navToggle.addEventListener("click", function () {
      var isOpen = navMenu.classList.contains("is-open");
      if (isOpen) {
        closeNav();
      } else {
        openNav();
      }
    });

    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape") {
        closeNav();
      }
    });

    document.addEventListener("click", function (event) {
      if (!navMenu.classList.contains("is-open")) return;
      if (navToggle.contains(event.target) || navMenu.contains(event.target)) return;
      closeNav();
    });
  }

  navLinks.forEach(function (link) {
    link.addEventListener("click", function () {
      closeNav();
    });
  });

  document.querySelectorAll('a[href^="#"]').forEach(function (anchor) {
    anchor.addEventListener("click", function (event) {
      var targetId = anchor.getAttribute("href");
      if (targetId === "#" || targetId === "#top") return;

      var target = document.querySelector(targetId);
      if (!target) return;

      event.preventDefault();
      var headerHeight = parseInt(getComputedStyle(document.documentElement).getPropertyValue("--header-height"), 10) || 72;
      var top = target.getBoundingClientRect().top + window.scrollY - headerHeight;

      window.scrollTo({ top: top, behavior: "smooth" });
    });
  });

  function isValidEmail(value) {
    return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value);
  }

  function showMessage(text, type) {
    if (!formMessage) return;
    formMessage.textContent = text;
    formMessage.className = "cta__message cta__message--" + type;
  }

  function clearMessage() {
    if (!formMessage) return;
    formMessage.textContent = "";
    formMessage.className = "cta__message";
  }

  if (form && emailInput) {
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      clearMessage();

      var email = emailInput.value.trim();

      if (!email) {
        showMessage("Please enter your email address.", "error");
        emailInput.focus();
        return;
      }

      if (!isValidEmail(email)) {
        showMessage("Please enter a valid email address.", "error");
        emailInput.focus();
        return;
      }

      showMessage("You're on the list! We'll email you when eStandards launches.", "success");
      emailInput.value = "";
    });

    emailInput.addEventListener("input", clearMessage);
  }

  var pricingToggleBtns = document.querySelectorAll(".pricing__toggle-btn");
  var pricingAmounts = document.querySelectorAll(".pricing-card__amount[data-monthly]");
  var pricingPeriods = document.querySelectorAll(".pricing-card__period[data-monthly]");

  function setBilling(period) {
    pricingToggleBtns.forEach(function (btn) {
      var isActive = btn.getAttribute("data-billing") === period;
      btn.classList.toggle("is-active", isActive);
      btn.setAttribute("aria-pressed", isActive ? "true" : "false");
    });

    pricingAmounts.forEach(function (el) {
      el.textContent = el.getAttribute("data-" + period);
    });

    pricingPeriods.forEach(function (el) {
      el.textContent = el.getAttribute("data-" + period);
    });
  }

  pricingToggleBtns.forEach(function (btn) {
    btn.addEventListener("click", function () {
      setBilling(btn.getAttribute("data-billing"));
    });
  });
})();
