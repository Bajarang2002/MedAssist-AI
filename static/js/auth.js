document.addEventListener("DOMContentLoaded", function () {
    const ACCESS_KEY = "medassist_access_token";
    const REFRESH_KEY = "medassist_refresh_token";

    function storeTokens(accessToken, refreshToken) {
        if (accessToken) {
            localStorage.setItem(ACCESS_KEY, accessToken);
        }
        if (refreshToken) {
            localStorage.setItem(REFRESH_KEY, refreshToken);
        }
    }

    function showAlert(box, message, type) {
        if (!box) return;
        box.className = "alert " + (type === "success" ? "alert-success" : type === "info" ? "alert-info" : "alert-error");
        box.textContent = message;
        box.classList.remove("hidden");
    }

    function hideAlert(box) {
        if (!box) return;
        box.classList.add("hidden");
    }

    // Password visibility toggles
    document.querySelectorAll(".toggle-pw-btn").forEach(function (btn) {
        btn.addEventListener("click", function () {
            const targetId = btn.dataset.target;
            const input = document.getElementById(targetId);
            if (!input) return;
            const isHidden = input.type === "password";
            input.type = isHidden ? "text" : "password";
            btn.textContent = isHidden ? "Hide" : "Show";
        });
    });

    // Password strength meter
    function bindStrengthMeter(inputId, fillId, textId) {
        const pwInput = document.getElementById(inputId);
        const fill = document.getElementById(fillId);
        const text = document.getElementById(textId);
        if (!pwInput || !fill || !text) return;

        pwInput.addEventListener("input", function () {
            const val = pwInput.value || "";
            let score = 0;
            if (val.length >= 8) score++;
            if (/[A-Z]/.test(val) && /[a-z]/.test(val)) score++;
            if (/\d/.test(val)) score++;
            if (/[^A-Za-z0-9]/.test(val)) score++;

            const levels = [
                { width: "0%", color: "#e2e8f0", label: "Use at least 8 characters with letters and numbers" },
                { width: "25%", color: "#ef4444", label: "Weak — add numbers and mixed case" },
                { width: "55%", color: "#f59e0b", label: "Fair — add uppercase or symbols" },
                { width: "80%", color: "#1463ff", label: "Good password strength" },
                { width: "100%", color: "#16a34a", label: "Strong password" },
            ];
            const lvl = val.length === 0 ? levels[0] : levels[Math.max(1, score)];
            fill.style.width = lvl.width;
            fill.style.background = lvl.color;
            text.textContent = lvl.label;
        });
    }

    bindStrengthMeter("signupPassword", "pwStrengthFill", "pwStrengthText");
    bindStrengthMeter("resetNewPassword", "resetPwStrengthFill", "resetPwStrengthText");

    // Login Form
    const loginForm = document.getElementById("loginForm");
    if (loginForm) {
        const alertBox = document.getElementById("loginAlert");
        const submitBtn = document.getElementById("loginSubmitBtn");

        loginForm.addEventListener("submit", async function (e) {
            e.preventDefault();
            hideAlert(alertBox);

            const email = document.getElementById("loginEmail").value.trim();
            const password = document.getElementById("loginPassword").value;

            submitBtn.disabled = true;
            submitBtn.textContent = "Signing in...";

            try {
                const res = await fetch("/api/auth/login", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    credentials: "same-origin",
                    body: JSON.stringify({ email, password }),
                });
                const data = await res.json();
                if (!res.ok || !data.success) {
                    showAlert(alertBox, data.error || "Sign in failed.", "error");
                    submitBtn.disabled = false;
                    submitBtn.textContent = "Sign In to Dashboard";
                    return;
                }

                storeTokens(data.access_token, data.refresh_token);
                showAlert(alertBox, "Signed in! Redirecting to your dashboard...", "success");
                window.location.href = "/dashboard";
            } catch (err) {
                showAlert(alertBox, "Network error. Please check your connection.", "error");
                submitBtn.disabled = false;
                submitBtn.textContent = "Sign In to Dashboard";
            }
        });
    }

    // Signup Form
    const signupForm = document.getElementById("signupForm");
    if (signupForm) {
        const alertBox = document.getElementById("signupAlert");
        const submitBtn = document.getElementById("signupSubmitBtn");

        signupForm.addEventListener("submit", async function (e) {
            e.preventDefault();
            hideAlert(alertBox);

            const full_name = document.getElementById("signupName").value.trim();
            const email = document.getElementById("signupEmail").value.trim();
            const password = document.getElementById("signupPassword").value;
            const confirmPassword = document.getElementById("signupConfirmPassword").value;
            const termsAccepted = document.getElementById("acceptTerms").checked;

            if (password !== confirmPassword) {
                showAlert(alertBox, "Passwords do not match.", "error");
                return;
            }
            if (!termsAccepted) {
                showAlert(alertBox, "Please acknowledge the educational disclaimer to continue.", "error");
                return;
            }

            submitBtn.disabled = true;
            submitBtn.textContent = "Creating account...";

            try {
                const res = await fetch("/api/auth/signup", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    credentials: "same-origin",
                    body: JSON.stringify({ full_name, email, password }),
                });
                const data = await res.json();
                if (!res.ok || !data.success) {
                    showAlert(alertBox, data.error || "Unable to create account.", "error");
                    submitBtn.disabled = false;
                    submitBtn.textContent = "Create Account";
                    return;
                }

                storeTokens(data.access_token, data.refresh_token);
                showAlert(alertBox, "Account created! Entering dashboard...", "success");
                window.location.href = "/dashboard";
            } catch (err) {
                showAlert(alertBox, "Network error. Please try again.", "error");
                submitBtn.disabled = false;
                submitBtn.textContent = "Create Account";
            }
        });
    }

    // Forgot Password & Reset Flow
    const requestResetForm = document.getElementById("requestResetForm");
    const confirmResetForm = document.getElementById("confirmResetForm");
    if (requestResetForm && confirmResetForm) {
        const alertBox = document.getElementById("forgotAlert");
        const devCodeBanner = document.getElementById("devCodeBanner");
        const requestBtn = document.getElementById("requestResetBtn");
        const confirmBtn = document.getElementById("confirmResetBtn");
        const resetEmailDisplay = document.getElementById("resetEmailReadonly");
        const backToStep1Btn = document.getElementById("backToStep1Btn");

        let pendingEmail = "";

        requestResetForm.addEventListener("submit", async function (e) {
            e.preventDefault();
            hideAlert(alertBox);
            if (devCodeBanner) devCodeBanner.classList.add("hidden");

            pendingEmail = document.getElementById("forgotEmail").value.trim();
            requestBtn.disabled = true;
            requestBtn.textContent = "Sending verification code...";

            try {
                const res = await fetch("/api/auth/forgot-password", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ email: pendingEmail }),
                });
                const data = await res.json();
                if (!res.ok || !data.success) {
                    showAlert(alertBox, data.error || "Could not initiate password reset.", "error");
                    requestBtn.disabled = false;
                    requestBtn.textContent = "Send Verification Code";
                    return;
                }

                requestResetForm.classList.add("hidden");
                confirmResetForm.classList.remove("hidden");
                if (resetEmailDisplay) resetEmailDisplay.value = pendingEmail;

                showAlert(alertBox, data.message || "Check your email for the 6-digit code.", "success");
                if (data.dev_reset_code && devCodeBanner) {
                    devCodeBanner.textContent = "Local verification code (SMTP not configured): " + data.dev_reset_code;
                    devCodeBanner.classList.remove("hidden");
                    document.getElementById("resetCode").value = data.dev_reset_code;
                }
            } catch (err) {
                showAlert(alertBox, "Network error. Please try again.", "error");
            } finally {
                requestBtn.disabled = false;
                requestBtn.textContent = "Send Verification Code";
            }
        });

        if (backToStep1Btn) {
            backToStep1Btn.addEventListener("click", function () {
                confirmResetForm.classList.add("hidden");
                requestResetForm.classList.remove("hidden");
                hideAlert(alertBox);
                if (devCodeBanner) devCodeBanner.classList.add("hidden");
            });
        }

        confirmResetForm.addEventListener("submit", async function (e) {
            e.preventDefault();
            hideAlert(alertBox);

            const code = document.getElementById("resetCode").value.trim();
            const newPassword = document.getElementById("resetNewPassword").value;
            const confirmPassword = document.getElementById("resetConfirmPassword").value;

            if (newPassword !== confirmPassword) {
                showAlert(alertBox, "Passwords do not match.", "error");
                return;
            }

            confirmBtn.disabled = true;
            confirmBtn.textContent = "Resetting password...";

            try {
                const res = await fetch("/api/auth/reset-password", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        email: pendingEmail,
                        code: code,
                        new_password: newPassword,
                    }),
                });
                const data = await res.json();
                if (!res.ok || !data.success) {
                    showAlert(alertBox, data.error || "Password reset failed.", "error");
                    confirmBtn.disabled = false;
                    confirmBtn.textContent = "Reset Password";
                    return;
                }

                showAlert(alertBox, data.message + " Redirecting to Sign In...", "success");
                confirmResetForm.classList.add("hidden");
                setTimeout(function () {
                    window.location.href = "/login";
                }, 1500);
            } catch (err) {
                showAlert(alertBox, "Network error. Please try again.", "error");
                confirmBtn.disabled = false;
                confirmBtn.textContent = "Reset Password";
            }
        });
    }
});
