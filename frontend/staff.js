// Shared helpers for the staff pages (restaurant orders and reports),
// so each page does not repeat its own login check and fetch wrapper.

function $(id) {
    return document.getElementById(id);
}

async function api(method, path, body) {
    const options = {
        method: method,
        headers: { "Authorization": "Bearer " + sessionStorage.getItem("access_token") }
    };

    if (body) {
        options.headers["Content-Type"] = "application/json";
        options.body = JSON.stringify(body);
    }

    const response = await fetch(path, options);

    if (!response.ok) {
        let message = "Request failed (" + response.status + ")";

        if (response.status === 401) {
            message = "Your login has expired. Please log in again.";
        } else if (response.status === 403) {
            message = "You do not have permission to do that.";
        } else {
            try {
                const data = await response.json();
                if (typeof data.detail === "string") {
                    message = data.detail;
                } else if (Array.isArray(data.detail) && data.detail.length > 0) {
                    message = data.detail[0].msg;
                }
            } catch (error) {
                // Keep the generic message.
            }
        }

        const failure = new Error(message);
        failure.status = response.status;
        throw failure;
    }

    return response.status === 204 ? null : response.json();
}

// Returns the signed-in user if their role is allowed, otherwise shows why and returns null.
async function requireRole(allowedRoles, deniedText) {
    const message = $("access-message");

    if (!sessionStorage.getItem("access_token")) {
        message.textContent = "Please log in first.";
        return null;
    }

    try {
        const user = await api("GET", "/auth/me");
        if (!allowedRoles.includes(user.role)) {
            message.textContent = deniedText;
            return null;
        }
        message.hidden = true;
        return user;
    } catch (error) {
        if (error.status === 401) {
            sessionStorage.removeItem("access_token");
        }
        message.textContent = error.message;
        return null;
    }
}

function showError(text) {
    $("success").textContent = "";
    $("error").textContent = text;
}

function showSuccess(text) {
    $("error").textContent = "";
    $("success").textContent = text;
}

function money(value) {
    return "$" + Number(value).toFixed(2);
}

function label(status) {
    return status.replaceAll("_", " ");
}

// Small DOM builder so user data is always inserted as text, never as HTML.
function el(tag, text, className) {
    const node = document.createElement(tag);
    if (text !== undefined && text !== null) {
        node.textContent = text;
    }
    if (className) {
        node.className = className;
    }
    return node;
}
