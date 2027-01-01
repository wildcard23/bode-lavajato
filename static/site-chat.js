(() => {
  const root = document.querySelector("[data-site-chat]");
  if (!root) return;

  const endpoint = root.dataset.endpoint;
  const toggle = root.querySelector("[data-site-chat-toggle]");
  const close = root.querySelector("[data-site-chat-close]");
  const panel = root.querySelector("[data-site-chat-panel]");
  const form = root.querySelector("[data-site-chat-form]");
  const messages = root.querySelector("[data-site-chat-messages]");
  const nameWrapper = root.querySelector("[data-site-chat-name]");
  const nameInput = root.querySelector("#site-chat-name");
  const messageInput = root.querySelector("#site-chat-message");
  const error = root.querySelector("[data-site-chat-error]");
  const submit = root.querySelector("[data-site-chat-submit]");
  const confirmButton = root.querySelector("[data-site-chat-confirm]");
  const whatsappLink = root.querySelector("[data-site-chat-whatsapp]");
  const confirmationText = "Confirmo o agendamento combinado com a equipe.";
  const seen = new Set();
  let pollTimer;
  let submitting = false;
  let confirmationSent = false;

  function render(result) {
    const hasTeamReply = result.messages.some((message) => message.direction === "saida");
    confirmationSent = result.messages.some(
      (message) => message.direction === "entrada" && message.content === confirmationText,
    );
    confirmButton.hidden = !result.started || !hasTeamReply;
    confirmButton.disabled = confirmationSent;
    confirmButton.textContent = confirmationSent ? "Confirmação enviada" : "Confirmar agendamento";

    if (result.started) {
      nameWrapper.hidden = true;
      nameInput.required = false;
      if (whatsappLink && root.dataset.whatsappPhone && result.conversation_id) {
        const text = `Olá, quero continuar o atendimento do site (protocolo #${result.conversation_id}).`;
        whatsappLink.href = `https://wa.me/${root.dataset.whatsappPhone}?text=${encodeURIComponent(text)}`;
        whatsappLink.hidden = false;
      }
    }

    result.messages.forEach((message) => {
      if (seen.has(message.id)) return;
      seen.add(message.id);

      const row = document.createElement("div");
      row.className = `site-chat-message ${message.direction === "saida" ? "from-team" : "from-visitor"}`;
      const sender = document.createElement("strong");
      sender.textContent = message.direction === "saida" ? "Equipe" : "Você";
      const content = document.createElement("p");
      content.textContent = message.content;
      const timestamp = document.createElement("small");
      timestamp.textContent = message.created_at;
      row.append(sender, content, timestamp);
      messages.append(row);
    });

    if (result.messages.length) messages.scrollTop = messages.scrollHeight;
  }

  async function requestMessages() {
    try {
      const response = await fetch(endpoint, {headers: {"X-Requested-With": "XMLHttpRequest"}});
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || "Não foi possível carregar as mensagens.");
      render(result);
      if (error.textContent === "Não foi possível atualizar o chat.") error.textContent = "";
    } catch (_error) {
      error.textContent = "Não foi possível atualizar o chat.";
    }
  }

  function openPanel() {
    panel.hidden = false;
    toggle.setAttribute("aria-expanded", "true");
    requestMessages();
    pollTimer = window.setInterval(requestMessages, 5000);
    if (!nameWrapper.hidden) nameInput.focus();
    else messageInput.focus();
  }

  function closePanel() {
    panel.hidden = true;
    toggle.setAttribute("aria-expanded", "false");
    window.clearInterval(pollTimer);
    toggle.focus();
  }

  toggle.addEventListener("click", () => {
    if (panel.hidden) openPanel();
    else closePanel();
  });
  close.addEventListener("click", closePanel);

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (submitting) return;
    submitting = true;
    submit.disabled = true;
    confirmButton.disabled = true;
    error.textContent = "";
    try {
      const response = await fetch(endpoint, {
        method: "POST",
        body: new FormData(form),
        headers: {"X-Requested-With": "XMLHttpRequest"},
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || "Não foi possível enviar a mensagem.");
      render(result);
      messageInput.value = "";
      messageInput.focus();
    } catch (requestError) {
      error.textContent = requestError.message || "Não foi possível enviar a mensagem.";
    } finally {
      submitting = false;
      submit.disabled = false;
      confirmButton.disabled = confirmationSent;
    }
  });

  confirmButton.addEventListener("click", () => {
    if (submitting || confirmationSent) return;
    messageInput.value = confirmationText;
    form.requestSubmit();
  });
})();
