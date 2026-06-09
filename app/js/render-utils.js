/**
 * Normalization and rendering helpers for list vs paragraph fields.
 * Loaded before app.js — exposes functions on window.EStandardsRender.
 */
(function (global) {
  "use strict";

  var LIST_SPLIT = /\n+|;+\s*|\d+\.\s+/;

  function trim(str) {
    return (str || "").trim();
  }

  function repairCharSplitList(items) {
    if (!items || !items.length) return [];
    var asStrings = items.map(String);
    if (
      asStrings.length > 10 &&
      asStrings.every(function (x) {
        return x.length === 1;
      })
    ) {
      return [asStrings.join("").trim()];
    }
    return asStrings.map(trim).filter(Boolean);
  }

  function normalizeToArray(value) {
    if (value == null) return [];
    if (Array.isArray(value)) {
      return repairCharSplitList(value);
    }
    if (typeof value === "string") {
      var text = trim(value);
      if (!text) return [];
      var parts = text.split(LIST_SPLIT).map(trim).filter(Boolean);
      return parts.length ? parts : [text];
    }
    var cleaned = trim(String(value));
    return cleaned ? [cleaned] : [];
  }

  function normalizeToString(value) {
    if (value == null) return "";
    if (typeof value === "string") return trim(value);
    if (Array.isArray(value)) {
      return normalizeToArray(value).join(" ");
    }
    return trim(String(value));
  }

  /**
   * Returns { mode: 'empty'|'paragraph'|'list', text?, items? }
   * Single strings render as paragraphs; multi-item arrays/lists render as bullets.
   */
  function normalizeField(value) {
    if (value == null || value === "") {
      return { mode: "empty" };
    }
    if (Array.isArray(value)) {
      var items = repairCharSplitList(value);
      if (!items.length) return { mode: "empty" };
      if (items.length === 1) return { mode: "paragraph", text: items[0] };
      return { mode: "list", items: items };
    }
    if (typeof value === "string") {
      var text = trim(value);
      if (!text) return { mode: "empty" };
      var parts = text.split(LIST_SPLIT).map(trim).filter(Boolean);
      if (parts.length > 1) return { mode: "list", items: parts };
      return { mode: "paragraph", text: text };
    }
    return { mode: "paragraph", text: trim(String(value)) };
  }

  function renderListOrParagraph(value, escapeHtml, options) {
    options = options || {};
    var ulClass = options.ulClass || "checklist";
    var pClass = options.pClass || "field-paragraph";
    var itemClass = options.itemClass || "";
    var normalized = normalizeField(value);

    if (normalized.mode === "empty") return "";
    if (normalized.mode === "paragraph") {
      return '<p class="' + pClass + '">' + escapeHtml(normalized.text) + "</p>";
    }
    return (
      '<ul class="' +
      ulClass +
      '">' +
      normalized.items
        .map(function (item) {
          var li = "<li";
          if (itemClass) li += ' class="' + itemClass + '"';
          li += ">" + escapeHtml(item) + "</li>";
          return li;
        })
        .join("") +
      "</ul>"
    );
  }

  function renderBulletList(value, escapeHtml, ulClass) {
    var items = normalizeToArray(value);
    if (!items.length) return "";
    if (items.length === 1) {
      return '<p class="field-paragraph">' + escapeHtml(items[0]) + "</p>";
    }
    return (
      '<ul class="' +
      (ulClass || "checklist") +
      '">' +
      items
        .map(function (item) {
          return "<li>" + escapeHtml(item) + "</li>";
        })
        .join("") +
      "</ul>"
    );
  }

  global.EStandardsRender = {
    normalizeToArray: normalizeToArray,
    normalizeToString: normalizeToString,
    normalizeField: normalizeField,
    renderListOrParagraph: renderListOrParagraph,
    renderBulletList: renderBulletList,
  };
})(typeof window !== "undefined" ? window : globalThis);
