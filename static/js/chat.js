const form = document.getElementById("chatForm");
if (form) {
  const input = document.getElementById("chatInput");
  const messages = document.getElementById("chatMessages");
  const button = document.getElementById("sendButton");
  function bubble(text, who) {
    const el = document.createElement("div");
    el.className = "bubble " + who;
    el.textContent = text;
    messages.appendChild(el);
    messages.scrollTop = messages.scrollHeight;
    return el;
  }
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const message = input.value.trim();
    if (!message) return;
    bubble(message, "user");
    input.value = "";
    button.disabled = true;
    button.textContent = "Consultando...";
    const waiting = bubble("A IA está preparando uma resposta...", "assistant");
    try {
      const response = await fetch("/api/ia", {
        method: "POST",
        headers: {"Content-Type": "application/json", "X-CSRFToken": document.querySelector('input[name="csrf_token"]')?.value || ""},
        body: JSON.stringify({message})
      });
      const data = await response.json();
      waiting.textContent = data.answer || data.error || "Não foi possível obter resposta.";
    } catch (error) {
      waiting.textContent = "Falha de conexão. Tente novamente.";
    } finally {
      button.disabled = false;
      button.textContent = "Enviar ↗";
      input.focus();
    }
  });
}
