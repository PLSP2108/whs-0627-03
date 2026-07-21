(() => {
    "use strict";

    const app = document.getElementById("chat-app");
    if (!app) return;

    const messages = document.getElementById("chat-messages");
    const form = document.getElementById("chat-form");
    const input = document.getElementById("chat-input");
    const sendButton = document.getElementById("chat-send");
    const status = document.getElementById("chat-status");
    const error = document.getElementById("chat-error");
    const currentUser = app.dataset.currentUser;
    let socket;
    let reconnectAttempts = 0;
    let manuallyClosed = false;

    const scrollToLatest = () => {
        messages.scrollTop = messages.scrollHeight;
    };

    const setConnected = (connected) => {
        input.disabled = !connected;
        sendButton.disabled = !connected;
        status.textContent = connected ? "연결됨" : "연결 끊김";
        status.classList.toggle("chat-status-online", connected);
    };

    const appendMessage = (payload) => {
        document.getElementById("chat-empty")?.remove();
        const article = document.createElement("article");
        article.className = "chat-message";
        if (payload.sender === currentUser) article.classList.add("chat-message-own");

        const meta = document.createElement("div");
        meta.className = "chat-message-meta";
        const sender = document.createElement("strong");
        sender.textContent = payload.sender;
        const time = document.createElement("time");
        const createdAt = new Date(payload.created_at);
        time.dateTime = payload.created_at;
        time.textContent = createdAt.toLocaleString("ko-KR", {
            month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit"
        });
        meta.append(sender, time);

        const body = document.createElement("p");
        body.textContent = payload.content;
        article.append(meta, body);
        messages.append(article);
        while (messages.querySelectorAll(".chat-message").length > 200) {
            messages.querySelector(".chat-message")?.remove();
        }
        scrollToLatest();
    };

    const connect = () => {
        const scheme = window.location.protocol === "https:" ? "wss" : "ws";
        socket = new WebSocket(`${scheme}://${window.location.host}${app.dataset.websocketPath}`);
        status.textContent = "연결 중";

        socket.addEventListener("open", () => {
            reconnectAttempts = 0;
            error.textContent = "";
            setConnected(true);
            input.focus();
        });

        socket.addEventListener("message", (event) => {
            let payload;
            try { payload = JSON.parse(event.data); } catch { return; }
            if (payload.type === "message") appendMessage(payload);
            if (payload.type === "error") error.textContent = payload.message || "메시지를 처리할 수 없습니다.";
        });

        socket.addEventListener("close", () => {
            setConnected(false);
            if (!manuallyClosed && reconnectAttempts < 5) {
                reconnectAttempts += 1;
                window.setTimeout(connect, Math.min(1000 * (2 ** reconnectAttempts), 10000));
            } else if (!manuallyClosed) {
                error.textContent = "채팅 연결이 끊겼습니다. 페이지를 새로고침해 주세요.";
            }
        });

        socket.addEventListener("error", () => {
            error.textContent = "채팅 서버에 연결할 수 없습니다.";
        });
    };

    form.addEventListener("submit", (event) => {
        event.preventDefault();
        const message = input.value.trim();
        if (!message || message.length > 1000 || socket.readyState !== WebSocket.OPEN) return;
        socket.send(JSON.stringify({message}));
        input.value = "";
        error.textContent = "";
    });

    input.addEventListener("keydown", (event) => {
        if (event.key === "Enter" && !event.shiftKey) {
            event.preventDefault();
            form.requestSubmit();
        }
    });

    window.addEventListener("beforeunload", () => {
        manuallyClosed = true;
        socket?.close();
    });

    scrollToLatest();
    connect();
})();

