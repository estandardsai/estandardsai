(function () {
  "use strict";

  var SESSION_KEY = "estandards_session_id";
  var EMAIL_KEY = "estandards_email";

  var loginScreen = document.getElementById("login-screen");
  var appMain = document.getElementById("app-main");
  var loginForm = document.getElementById("login-form");
  var loginError = document.getElementById("login-error");
  var queryForm = document.getElementById("query-form");
  var questionInput = document.getElementById("question");
  var submitBtn = document.getElementById("submit-btn");
  var queryError = document.getElementById("query-error");
  var chatHistory = document.getElementById("chat-history");
  var resultsEl = document.getElementById("results");
  var resultsContent = document.getElementById("results-content");
  var resultsEmpty = document.getElementById("results-empty");
  var loadingEl = document.getElementById("loading");
  var indexStatus = document.getElementById("index-status");
  var usageStatus = document.getElementById("usage-status");
  var sourceDrawer = document.getElementById("source-drawer");
  var sourceDrawerTitle = document.getElementById("source-drawer-title");
  var sourceDrawerContent = document.getElementById("source-drawer-content");
  var closeSourceDrawerBtn = document.getElementById("close-source-drawer");

  var lastResponse = null;
  var currentMode = "design_engineer";
  var sourceIndex = {};
  var Render = window.EStandardsRender;

  function getSessionId() {
    return localStorage.getItem(SESSION_KEY);
  }

  function setSession(sessionId, email) {
    localStorage.setItem(SESSION_KEY, sessionId);
    localStorage.setItem(EMAIL_KEY, email);
  }

  function apiHeaders() {
    var headers = { "Content-Type": "application/json" };
    var sid = getSessionId();
    if (sid) headers["X-Session-Id"] = sid;
    return headers;
  }

  function showApp() {
    loginScreen.classList.add("hidden");
    appMain.classList.remove("hidden");
  }

  function showLogin() {
    loginScreen.classList.remove("hidden");
    appMain.classList.add("hidden");
  }

  function escapeHtml(str) {
    var div = document.createElement("div");
    div.textContent = str || "";
    return div.innerHTML;
  }

  function buildSourceIndex(data) {
    var index = {};
    if (!data || !data.topics) return index;
    data.topics.forEach(function (topic) {
      (topic.requirements || []).forEach(function (req) {
        var refs = req.citations && req.citations.length ? req.citations : [];
        refs.forEach(function (cit) {
          if (cit.valid && cit.requirement_id) {
            index[cit.label] = cit.requirement_id;
          }
        });
        (req.source_citations || []).forEach(function (label) {
          if (req.requirement_ids && req.requirement_ids.length && !index[label]) {
            index[label] = req.requirement_ids[0];
          }
        });
      });
      (topic.source_citations || []).forEach(function (cit) {
        if (cit.valid && cit.requirement_id) {
          index[cit.label] = cit.requirement_id;
        }
      });
    });
    return index;
  }

  function renderCitationItem(cit) {
    if (typeof cit === "string") {
      var reqId = sourceIndex[cit] || null;
      if (reqId) {
        return (
          '<button type="button" class="source-ref-link" data-requirement-id="' +
          escapeHtml(reqId) +
          '">' +
          escapeHtml(cit) +
          "</button>"
        );
      }
      return (
        '<span class="source-ref-unavailable" title="Citation unavailable">' +
        escapeHtml(cit) +
        "</span>"
      );
    }
    if (cit.valid && cit.requirement_id) {
      return (
        '<button type="button" class="source-ref-link" data-requirement-id="' +
        escapeHtml(cit.requirement_id) +
        '" data-citation="' +
        escapeHtml(cit.label) +
        '">' +
        escapeHtml(cit.label) +
        "</button>"
      );
    }
    return (
      '<span class="source-ref-unavailable" title="Citation unavailable">' +
      escapeHtml(cit.label || cit) +
      "</span>"
    );
  }

  function renderCitationLink(citation, requirementId) {
    if (requirementId) {
      return (
        '<button type="button" class="source-ref-link" data-requirement-id="' +
        escapeHtml(requirementId) +
        '" data-citation="' +
        escapeHtml(citation) +
        '">' +
        escapeHtml(citation) +
        "</button>"
      );
    }
    return renderCitationItem(citation);
  }

  function renderCitationLinks(citations) {
    var items;
    if (Array.isArray(citations)) {
      if (citations.length && typeof citations[0] === "object" && citations[0] !== null) {
        items = citations;
      } else {
        items = Render.normalizeToArray(citations);
      }
    } else {
      items = Render.normalizeToArray(citations);
    }
    if (!items.length) return "";
    return items
      .map(function (cit) {
        return renderCitationItem(cit);
      })
      .join('<span class="source-ref-sep"> · </span>');
  }

  function renderSourceCitationCell(source, section, requirementId) {
    var citation = section && section !== "—" ? source + " " + section : source;
    return renderCitationLink(citation, requirementId);
  }

  function renderSourceBlock(source) {
    return (
      '<article class="source-detail">' +
      '<div class="source-detail__label">' +
      escapeHtml(source.citation) +
      " · p." +
      source.page +
      (source.source_file ? " · " + escapeHtml(source.source_file) : "") +
      "</div>" +
      '<div class="source-detail__requirement">' +
      "<strong>Requirement</strong>" +
      "<p>" +
      escapeHtml(source.requirement_text) +
      "</p></div>" +
      '<div class="source-detail__page">' +
      "<strong>PDF page text</strong>" +
      '<pre class="source-detail__page-text">' +
      escapeHtml(source.page_text || source.page_excerpt || "Page text not available.") +
      "</pre></div></article>"
    );
  }

  function openSourceDrawer(title) {
    sourceDrawerTitle.textContent = title || "Source Reference";
    sourceDrawer.classList.remove("hidden");
  }

  function closeSourceDrawer() {
    sourceDrawer.classList.add("hidden");
  }

  async function openSourceFromElement(el) {
    var requirementId = el.getAttribute("data-requirement-id");
    var citation = el.getAttribute("data-citation");
    sourceDrawerContent.innerHTML = '<p class="loading-inline">Loading source…</p>';
    openSourceDrawer(citation || "Source Reference");

    try {
      var url;
      if (requirementId) {
        url = "/api/source/requirement/" + encodeURIComponent(requirementId);
      } else if (citation) {
        url = "/api/source/citation?citation=" + encodeURIComponent(citation);
      } else {
        sourceDrawerContent.innerHTML = "<p class=\"form-error\">No source link available.</p>";
        return;
      }

      var res = await fetch(url, { headers: apiHeaders() });
      var data = await res.json();

      if (!res.ok) {
        sourceDrawerContent.innerHTML =
          '<p class="citation-unavailable-msg">' +
          escapeHtml(data.detail || data.message || "Citation unavailable") +
          "</p>";
        return;
      }

      if (data.requirement_text) {
        sourceDrawerTitle.textContent = data.citation || citation || "Source Reference";
        sourceDrawerContent.innerHTML = renderSourceBlock(data);
        return;
      }

      if (data.sources && data.sources.length) {
        sourceDrawerTitle.textContent = data.citation || citation || "Source Reference";
        sourceDrawerContent.innerHTML = data.sources.map(renderSourceBlock).join("");
        return;
      }

      sourceDrawerContent.innerHTML =
        '<p class="citation-unavailable-msg">' +
        escapeHtml(data.message || "Citation unavailable") +
        "</p>";
    } catch (_err) {
      sourceDrawerContent.innerHTML = "<p class=\"form-error\">Could not load source.</p>";
    }
  }

  function bindSourceLinks(container) {
    container.querySelectorAll(".source-ref-link").forEach(function (btn) {
      btn.addEventListener("click", function () {
        openSourceFromElement(btn);
      });
    });
  }

  closeSourceDrawerBtn.addEventListener("click", closeSourceDrawer);

  function renderWarnings(data) {
    var html = "";
    if (data.may_be_incomplete) {
      html += '<p class="incomplete-flag">Results may be incomplete.</p>';
    }
    if (Render.normalizeToArray(data.incompleteness_reasons).length) {
      html +=
        '<div class="incomplete-reasons">' +
        Render.renderBulletList(data.incompleteness_reasons, escapeHtml, "checklist") +
        "</div>";
    }
    if (data.missing_referenced_standards && data.missing_referenced_standards.length) {
      html +=
        '<div class="missing-refs"><h3>Referenced standards not in corpus</h3>' +
        Render.renderBulletList(
          data.missing_referenced_standards.map(function (item) {
            return item.reference;
          }),
          escapeHtml,
          "checklist"
        ) +
        "</div>";
    }
    return html;
  }

  function renderDesignEngineer(data) {
    var html = renderWarnings(data);

    if (data.executive_summary) {
      html +=
        '<section class="guide-section">' +
        "<h2>Executive Summary</h2>" +
        '<p class="guide-summary">' +
        escapeHtml(data.executive_summary) +
        "</p></section>";
    }

    if (data.design_inputs && Render.normalizeToArray(data.design_inputs).length) {
      html +=
        '<section class="guide-section">' +
        "<h2>Design Inputs</h2>" +
        '<p class="guide-section__lead">Information you must determine before design:</p>' +
        Render.renderListOrParagraph(data.design_inputs, escapeHtml, { ulClass: "checklist" }) +
        "</section>";
    }

    if (data.topics && data.topics.length) {
      data.topics.forEach(function (topic) {
        html += '<section class="topic-card">';
        html += '<h2 class="topic-card__title">' + escapeHtml(topic.topic) + "</h2>";

        if (topic.summary) {
          html +=
            '<p class="topic-card__summary">' +
            escapeHtml(Render.normalizeToString(topic.summary)) +
            "</p>";
        }

        if (topic.requirements && topic.requirements.length) {
          html += '<ul class="checklist checklist--with-sources">';
          topic.requirements.forEach(function (req) {
            html += "<li>";
            html += escapeHtml(Render.normalizeToString(req.text));
            if (req.citations && req.citations.length) {
              html +=
                '<div class="inline-sources">' +
                renderCitationLinks(req.citations) +
                "</div>";
            } else if (Render.normalizeToArray(req.source_citations).length) {
              html +=
                '<div class="inline-sources">' +
                renderCitationLinks(req.source_citations) +
                "</div>";
            }
            html += "</li>";
          });
          html += "</ul>";
        }

        var engineerNotes = Render.normalizeToString(topic.engineer_notes);
        if (engineerNotes) {
          html +=
            '<div class="engineer-notes">' +
            "<strong>Engineer Notes:</strong> " +
            escapeHtml(engineerNotes) +
            "</div>";
        }

        if (Render.normalizeField(topic.design_considerations).mode !== "empty") {
          html +=
            '<div class="design-considerations">' +
            "<strong>Design Considerations</strong>" +
            Render.renderListOrParagraph(topic.design_considerations, escapeHtml, {
              ulClass: "checklist",
              pClass: "field-paragraph",
            }) +
            "</div>";
        }

        if (
          (topic.source_citations && topic.source_citations.length) ||
          Render.normalizeToArray(topic.source_references).length
        ) {
          html +=
            '<div class="source-refs">' +
            "<strong>Source References:</strong> " +
            renderCitationLinks(
              topic.source_citations && topic.source_citations.length
                ? topic.source_citations
                : topic.source_references
            ) +
            "</div>";
        }

        html += "</section>";
      });
    }

    if (data.deliverables && data.deliverables.length) {
      html +=
        '<section class="guide-section deliverables-section">' +
        "<h2>Design Deliverables Required</h2>" +
        '<ul class="deliverables-list">';
      data.deliverables.forEach(function (d) {
        html += "<li><strong>" + escapeHtml(Render.normalizeToString(d.name)) + "</strong>";
        var desc = Render.normalizeToString(d.description);
        if (desc) {
          html += " — " + escapeHtml(desc);
        }
        if (Render.normalizeToArray(d.source_citations).length) {
          html +=
            '<div class="inline-sources">' +
            renderCitationLinks(d.source_citations) +
            "</div>";
        }
        html += "</li>";
      });
      html += "</ul></section>";
    }

    if (Render.normalizeToArray(data.referenced_standards).length) {
      html +=
        '<section class="guide-section">' +
        "<h2>Referenced Standards</h2>" +
        Render.renderBulletList(data.referenced_standards, escapeHtml, "ref-standards-list") +
        "</section>";
    }

    if (data.requirements_analyzed) {
      html +=
        '<p class="meta-footer">' +
        escapeHtml(String(data.requirements_analyzed)) +
        " source requirements analyzed</p>";
    }

    return html;
  }

  function renderCompliance(data) {
    var html = renderWarnings(data);

    html += '<section class="guide-section"><h2>Compliance View</h2>';
    html +=
      '<p class="guide-section__lead">Granular requirements with source citations for AHJ review. Click a source to view PDF text.</p>';

    if (!data.compliance_items || !data.compliance_items.length) {
      html += '<p class="results-empty-msg">No compliance items available.</p>';
    } else {
      html +=
        '<table class="compliance-table">' +
        "<thead><tr><th>Requirement</th><th>Source</th><th>Section</th></tr></thead><tbody>";
      data.compliance_items.forEach(function (item) {
        html +=
          "<tr><td>" +
          escapeHtml(item.requirement) +
          "</td><td>" +
          renderSourceCitationCell(item.source, item.section, item.requirement_id) +
          "</td><td>" +
          (item.requirement_id
            ? renderCitationLink(item.source + " " + item.section, item.requirement_id)
            : escapeHtml(item.section)) +
          "</td></tr>";
      });
      html += "</tbody></table>";
    }

    html += "</section>";
    return html;
  }

  function renderTraceability(data) {
    var html = renderWarnings(data);

    html += '<section class="guide-section"><h2>Traceability View</h2>';
    html +=
      '<p class="guide-section__lead">Exact code language for audits. Click a source citation to view the full PDF page.</p>';

    if (!data.traceability_items || !data.traceability_items.length) {
      html += '<p class="results-empty-msg">No traceability items available.</p>';
    } else {
      var byTopic = {};
      data.traceability_items.forEach(function (item) {
        var topic = item.topic || "General";
        if (!byTopic[topic]) byTopic[topic] = [];
        byTopic[topic].push(item);
      });

      Object.keys(byTopic)
        .sort()
        .forEach(function (topic) {
          html += '<section class="trace-topic"><h3>' + escapeHtml(topic) + "</h3>";
          byTopic[topic].forEach(function (item) {
            var citation =
              item.section && item.section !== "—"
                ? item.source + " " + item.section
                : item.source;
            html +=
              '<article class="trace-item">' +
              '<p class="trace-item__text">' +
              escapeHtml(item.requirement_text) +
              "</p>" +
              '<div class="trace-item__meta">' +
              renderCitationLink(citation, item.requirement_id) +
              (item.requirement_type
                ? ' <span class="trace-item__type">' + escapeHtml(item.requirement_type) + "</span>"
                : "") +
              "</div></article>";
          });
          html += "</section>";
        });
    }

    html += "</section>";
    return html;
  }

  function renderCurrentView() {
    if (!lastResponse) return;
    var html = "";
    if (currentMode === "compliance") {
      html = renderCompliance(lastResponse);
    } else if (currentMode === "traceability") {
      html = renderTraceability(lastResponse);
    } else {
      html = renderDesignEngineer(lastResponse);
    }
    resultsContent.innerHTML = html;
    bindSourceLinks(resultsContent);
  }

  function setViewMode(mode) {
    currentMode = mode;
    document.querySelectorAll(".view-mode-btn").forEach(function (btn) {
      var active = btn.getAttribute("data-mode") === mode;
      btn.classList.toggle("view-mode-btn--active", active);
      btn.setAttribute("aria-selected", active ? "true" : "false");
    });
    renderCurrentView();
  }

  document.querySelectorAll(".view-mode-btn").forEach(function (btn) {
    btn.addEventListener("click", function () {
      setViewMode(btn.getAttribute("data-mode"));
    });
  });

  async function fetchHealth() {
    try {
      var res = await fetch("/api/health");
      var data = await res.json();
      if (data.index_ready) {
        indexStatus.textContent =
          data.requirement_count + " requirements · " + data.chunk_count + " chunks";
        indexStatus.className = "status-badge status-badge--ok";
      } else {
        indexStatus.textContent = "Index empty — add PDFs & reindex";
        indexStatus.className = "status-badge status-badge--warn";
      }
    } catch (_err) {
      indexStatus.textContent = "API offline";
      indexStatus.className = "status-badge status-badge--warn";
    }
  }

  async function fetchUsage() {
    var sid = getSessionId();
    if (!sid) return;
    try {
      var res = await fetch("/api/auth/status", { headers: apiHeaders() });
      var data = await res.json();
      if (data.authenticated) {
        usageStatus.textContent = data.messages_remaining + " messages left this month";
      }
    } catch (_err) {
      usageStatus.textContent = "";
    }
  }

  loginForm.addEventListener("submit", async function (event) {
    event.preventDefault();
    loginError.textContent = "";
    var email = document.getElementById("email").value.trim();
    var inviteCode = document.getElementById("invite-code").value.trim();

    try {
      var res = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: email, invite_code: inviteCode }),
      });
      var data = await res.json();
      if (!res.ok) {
        loginError.textContent = data.detail || "Login failed.";
        return;
      }
      setSession(data.session_id, data.email);
      usageStatus.textContent = data.messages_remaining + " messages left this month";
      showApp();
      fetchHealth();
    } catch (_err) {
      loginError.textContent = "Could not reach the API. Is the server running?";
    }
  });

  function addChatBubble(text) {
    var bubble = document.createElement("div");
    bubble.className = "chat-bubble chat-bubble--user";
    bubble.textContent = text;
    chatHistory.appendChild(bubble);
    chatHistory.scrollTop = chatHistory.scrollHeight;
  }

  queryForm.addEventListener("submit", async function (event) {
    event.preventDefault();
    queryError.textContent = "";
    var question = questionInput.value.trim();
    if (!question) return;

    submitBtn.disabled = true;
    loadingEl.classList.remove("hidden");
    resultsEl.classList.add("hidden");
    addChatBubble(question);

    try {
      var res = await fetch("/api/query", {
        method: "POST",
        headers: apiHeaders(),
        body: JSON.stringify({ question: question, output_mode: currentMode }),
      });
      var data = {};
      try {
        data = await res.json();
      } catch (_parseErr) {
        queryError.textContent = "Server error (" + res.status + "). Check that uvicorn is running.";
        loadingEl.classList.add("hidden");
        submitBtn.disabled = false;
        return;
      }
      if (!res.ok) {
        queryError.textContent = data.detail || "Query failed (" + res.status + ").";
        loadingEl.classList.add("hidden");
        submitBtn.disabled = false;
        return;
      }
      lastResponse = data;
      sourceIndex = buildSourceIndex(data);
      renderCurrentView();
      resultsEl.classList.remove("hidden");
      resultsEmpty.classList.add("hidden");
      questionInput.value = "";
      fetchUsage();
    } catch (_err) {
      queryError.textContent = "Could not reach the API.";
    }

    loadingEl.classList.add("hidden");
    submitBtn.disabled = false;
  });

  if (getSessionId()) {
    showApp();
    fetchUsage();
  } else {
    showLogin();
  }
  fetchHealth();
})();
