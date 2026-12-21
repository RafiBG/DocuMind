// Conversation ID
let conversationId = sessionStorage.getItem(
    "documind_conversation_id"
);

if (!conversationId) {
    conversationId = crypto.randomUUID();

    sessionStorage.setItem(
        "documind_conversation_id",
        conversationId
    );
}


// DOM elements
const uploadInput = document.getElementById("pdf-upload");
const uploadStatus = document.getElementById("upload-status");
const documentList = document.getElementById("document-list");

const chatForm = document.getElementById("chat-form");
const questionInput = document.getElementById("question-input");
const sendButton = document.getElementById("send-button");
const chatMessages = document.getElementById("chat-messages");


// Switching to documents-only starts a new conversation, so earlier web
// answers in the history cannot leak into it.
document.getElementById("documents-only").addEventListener("change", (event) => {
    if (event.target.checked) {
        conversationId = crypto.randomUUID();
        sessionStorage.setItem("documind_conversation_id", conversationId);
    }
});


// Upload document
uploadInput.addEventListener("change", async () => {
    const file = uploadInput.files[0];

    if (!file) {
        return;
    }

    uploadStatus.textContent = `Uploading ${file.name}...`;

    const formData = new FormData();
    formData.append("file", file);

    try {
        const response = await fetch("/api/documents/upload", {
            method: "POST",
            body: formData
        });

        const result = await response.json();
        // Debugging: Log the API response to the console for inspection
        console.log("[DocuMind] API response:", result);
        console.log("[DocuMind] Tools used:", result.tools_used);
        console.log("[DocuMind] Sources:", result.sources);

        if (!response.ok) {
            throw new Error(result.detail || "Upload failed.");
        }

        uploadStatus.textContent =
            `Processed ${result.filename}: ${result.pages} pages, ${result.chunks} chunks.`;

        addDocument(result.filename);

    } catch (error) {
        uploadStatus.textContent = error.message;

    } finally {
        uploadInput.value = "";
    }
});


// Add uploaded document to sidebar
function addDocument(filename) {
    const emptyMessage = document.querySelector(".empty-documents");

    if (emptyMessage) {
        emptyMessage.remove();
    }

    // Avoid duplicate names in the sidebar
    const existingDocuments = Array.from(
        documentList.querySelectorAll(".document-item")
    );

    const existing = existingDocuments.find(
        item => item.dataset.filename === filename
    );

    if (existing) {
        return;
    }

    const item = document.createElement("div");
    item.className = "document-item";
    item.dataset.filename = filename;

    const icon = document.createElement("span");
    icon.className = "document-icon";
    icon.textContent = "📄";

    const name = document.createElement("span");
    name.textContent = filename;

    item.append(icon, name);
    documentList.appendChild(item);
}


// Send question
chatForm.addEventListener("submit", async (event) => {
    event.preventDefault();

    const question = questionInput.value.trim();

    if (!question) {
        return;
    }

    addMessage("user", question);

    questionInput.value = "";
    questionInput.style.height = "auto";

    sendButton.disabled = true;

    const loading = addLoadingMessage();

    try {
        const response = await fetch("/api/chat/stream", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                question: question,
                conversation_id: conversationId,
                documents_only: document.getElementById("documents-only").checked
            })
        });

        if (!response.ok) {
            const result = await response.json().catch(() => ({}));
            throw new Error(result.detail || "Chat request failed.");
        }

        // Bubble that grows as tokens arrive.
        let streamBody = null;
        let streamMessage = null;
        let rawAnswer = "";
        let buffer = "";

        const reader = response.body.getReader();
        const decoder = new TextDecoder();

        while (true) {
            const { done, value } = await reader.read();
            if (done) {
                break;
            }

            buffer += decoder.decode(value, { stream: true });

            // SSE events are separated by a blank line.
            let separatorIndex;

            while ((separatorIndex = buffer.indexOf("\n\n")) !== -1) {
                const rawEvent = buffer.slice(0, separatorIndex);
                buffer = buffer.slice(separatorIndex + 2);

                for (const line of rawEvent.split("\n")) {
                    if (!line.startsWith("data:")) {
                        continue;
                    }

                    const event = JSON.parse(line.slice(5).trim());

                    // A tool is running: update the status line.
                    if (event.type === "status") {
                        loading.textContent =
                            `DocuMind is using ${event.tool}...`;
                        continue;
                    }

                    // First token: replace the loader with the answer bubble.
                    if (event.type === "token") {
                        if (!streamBody) {
                            loading.remove();

                            const created = addMessage("assistant", "");
                            streamMessage = created.message;
                            streamBody = created.body;
                            streamBody.classList.add("streaming");
                        }

                        rawAnswer += event.content;
                        streamBody.textContent = rawAnswer;
                        chatMessages.scrollTop = chatMessages.scrollHeight;
                        continue;
                    }

                    if (event.type === "error") {
                        throw new Error(event.detail);
                    }

                    // Final event with sources.
                    if (event.type === "done") {
                        if (streamBody) {
                            streamBody.classList.remove("streaming");
                            renderMarkdown(streamBody, rawAnswer);
                            renderSources(streamMessage, event.sources);
                        } else {
                            loading.remove();
                            addMessage("assistant", event.answer, event.sources);
                        }
                    }
                }
            }
        }

        // Safety net: stream ended without a done event.
        if (streamBody) {
            streamBody.classList.remove("streaming");
        }

        loading.remove();

    } catch (error) {
        loading.remove();

        addMessage(
            "assistant",
            `Error: ${error.message}`
        );

    } finally {
        sendButton.disabled = false;
        questionInput.focus();
    }
});


// Create chat message
function addMessage(role, content, sources = []) {
    const welcome = document.querySelector(".welcome-message");

    if (welcome) {
        welcome.remove();
    }

    const message = document.createElement("div");
    message.className = `message ${role}-message`;

    const header = document.createElement("div");
    header.className = "message-header";
    header.textContent = role === "user" ? "You" : "DocuMind";

    const body = document.createElement("div");
    body.className = "message-content";

    if (role === "assistant") {
        renderMarkdown(body, content);
    } else {
        body.textContent = content;
    }

    message.append(header, body);

    // Display sources
    if (role === "assistant") {
        renderSources(message, sources);
    }

    chatMessages.appendChild(message);

    chatMessages.scrollTop = chatMessages.scrollHeight;

    return { message, body };
}


// Render source links under an assistant message
function renderSources(message, sources = []) {
    if (!Array.isArray(sources) || sources.length === 0) {
        return;
    }

    console.log("[DocuMind] Sources received:", sources);

    const sourceContainer = document.createElement("div");
    sourceContainer.className = "sources";

    const sourceTitle = document.createElement("h3");
    sourceTitle.textContent = "Sources";

    sourceContainer.appendChild(sourceTitle);

    for (const source of sources) {
        // A source with text is a <details>, so a click shows the excerpt.
        const sourceItem = document.createElement(source.excerpt ? "details" : "div");
        sourceItem.className = "source-item";

        // Website source from SearXNG or Website Reader.
        if (source.source_type === "web" && source.url) {
            let url;

            try {
                url = new URL(source.url);

                // Only allow HTTP and HTTPS links.
                if (!["http:", "https:"].includes(url.protocol)) {
                    continue;
                }
            } catch {
                continue;
            }

            const link = document.createElement("a");
            link.className = "source-link";
            link.textContent = source.title || url.hostname;
            link.href = url.href;
            link.target = "_blank";
            link.rel = "noopener noreferrer";

            const domain = document.createElement("span");
            domain.className = "source-domain";
            domain.textContent = source.domain || url.hostname;

            sourceItem.append(link, domain);
        }

        // Uploaded document source.
        else if (source.source_type === "document" || source.source) {
            const filename = document.createElement("span");
            filename.className = "source-filename";
            filename.textContent = source.source || "Unknown document";

            const page = document.createElement("span");
            page.className = "source-page";
            page.textContent = `Page ${source.page ?? "Unknown"}`;

            const head = source.excerpt ? document.createElement("summary") : sourceItem;
            head.append(filename, " ", page);

            if (source.excerpt) {
                const excerpt = document.createElement("p");
                excerpt.className = "source-excerpt";
                excerpt.textContent = source.excerpt;

                sourceItem.append(head, excerpt);
            }
        }

        if (sourceItem.children.length > 0) {
            sourceContainer.appendChild(sourceItem);
        }
    }

    if (sourceContainer.querySelector(".source-item")) {
        message.appendChild(sourceContainer);
    }
}


// Render AI answers as Markdown (DOMPurify)
function renderMarkdown(element, text) {
    try {
        element.innerHTML = DOMPurify.sanitize(marked.parse(text));
    } catch {
        element.textContent = text;
    }
}


// Loading indicator
function addLoadingMessage() {
    const message = document.createElement("div");
    message.className = "loading-message";
    message.textContent = "DocuMind is searching the documents...";

    chatMessages.appendChild(message);

    chatMessages.scrollTop = chatMessages.scrollHeight;

    return message;
}


// Enter sends message, Shift+Enter creates new line
questionInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();
        chatForm.requestSubmit();
    }
});


// Automatically resize input
questionInput.addEventListener("input", () => {
    questionInput.style.height = "auto";

    questionInput.style.height =
        `${questionInput.scrollHeight}px`;
});


// Theme toggle
document.getElementById("theme-toggle").addEventListener("click", () => {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    localStorage.setItem("documind_theme", next);
});


// Load already uploaded documents on page load
fetch("/api/documents/")
    .then(response => response.json())
    .then(result => result.documents.forEach(addDocument))
    .catch(() => {});
