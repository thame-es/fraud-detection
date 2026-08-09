/**
 * Client-Side Form Validation Module for FraudShield AI Banking Platform
 * Implements real-time input verification, visual field highlights, inline feedback,
 * and form submission prevention.
 */
document.addEventListener('DOMContentLoaded', () => {

    const patterns = {
        email: /^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$/,
        phone: /^\d{10}$/,
        username: /^[a-zA-Z0-9_]{3,30}$/,
        accountNumber: /^\d{10,16}$/,
        ifsc: /^[A-Z]{4}0[A-Z0-9]{6}$/i, // Standard 11 char IFSC pattern (e.g. FRAD0001024)
        amount: /^\d+(\.\d{1,2})?$/
    };

    /**
     * Validate a single input element
     */
    function validateField(field) {
        const value = field.value.trim();
        const validateTypes = (field.getAttribute('data-validate') || '').split(' ');
        const isRequired = field.hasAttribute('required') || validateTypes.includes('required');
        
        let isValid = true;
        let errorMessage = '';

        // 1. Mandatory Required Check
        if (isRequired && value === '') {
            isValid = false;
            const fieldLabel = getFieldLabel(field);
            errorMessage = `${fieldLabel} is required and cannot be empty.`;
        }
        
        // 2. Specialized Validation Rules
        if (isValid && value !== '') {
            if (field.type === 'email' || validateTypes.includes('email')) {
                if (!patterns.email.test(value)) {
                    isValid = false;
                    errorMessage = 'Please enter a valid email address (e.g., user@domain.com).';
                }
            } else if (validateTypes.includes('phone')) {
                if (!patterns.phone.test(value)) {
                    isValid = false;
                    errorMessage = 'Phone number must be exactly 10 numeric digits.';
                }
            } else if (validateTypes.includes('password')) {
                // Only enforce password complexity rules on registration/creation forms,
                // NEVER on the login form (login_password is explicitly excluded).
                const isLoginPassword = (field.id === 'login_password');
                if (!isLoginPassword) {
                    const minLength = parseInt(field.getAttribute('minlength') || '8', 10);
                    if (value.length < minLength) {
                        isValid = false;
                        errorMessage = `Password must be at least ${minLength} characters long.`;
                    }
                }
            } else if (validateTypes.includes('confirm-password')) {

                const matchTargetId = field.getAttribute('data-match');
                if (matchTargetId) {
                    const targetField = document.getElementById(matchTargetId);
                    if (targetField && value !== targetField.value) {
                        isValid = false;
                        errorMessage = 'Passwords do not match!';
                    }
                }
            } else if (validateTypes.includes('username')) {
                if (!patterns.username.test(value)) {
                    isValid = false;
                    errorMessage = 'Username must be 3-30 characters (letters, numbers, underscores).';
                }
            } else if (field.type === 'number' || validateTypes.includes('amount')) {
                const numVal = parseFloat(value);
                const minVal = parseFloat(field.getAttribute('min') || '0.01');
                if (isNaN(numVal) || numVal < minVal) {
                    isValid = false;
                    errorMessage = `Amount must be a positive number (minimum ₹${minVal}).`;
                }
            } else if (validateTypes.includes('account-number')) {
                if (!patterns.accountNumber.test(value)) {
                    isValid = false;
                    errorMessage = 'Account number must be 10-16 numeric digits.';
                }
            } else if (validateTypes.includes('ifsc')) {
                if (!patterns.ifsc.test(value)) {
                    isValid = false;
                    errorMessage = 'Invalid IFSC code format (e.g., FRAD0001024).';
                }
            }
        }

        // Apply UI Feedback
        setFieldFeedback(field, isValid, errorMessage);
        return isValid;
    }

    function getFieldLabel(field) {
        let labelText = '';
        if (field.id) {
            const label = document.querySelector(`label[for="${field.id}"]`);
            if (label) labelText = label.innerText.replace('*', '').trim();
        }
        if (!labelText) {
            const parentLabel = field.closest('.mb-3, .mb-4, .col-md-6, .col-md-5, .col-md-7')?.querySelector('label');
            if (parentLabel) labelText = parentLabel.innerText.replace('*', '').trim();
        }
        return labelText || field.placeholder || 'This field';
    }

    function setFieldFeedback(field, isValid, message) {
        let feedbackEl = field.parentNode.querySelector('.invalid-feedback-custom');
        
        if (!feedbackEl) {
            feedbackEl = document.createElement('div');
            feedbackEl.className = 'invalid-feedback-custom';
            field.parentNode.appendChild(feedbackEl);
        }

        if (isValid) {
            field.classList.remove('is-invalid');
            field.classList.add('is-valid');
            feedbackEl.classList.remove('show');
            feedbackEl.innerHTML = '';
        } else {
            field.classList.remove('is-valid');
            field.classList.add('is-invalid');
            feedbackEl.classList.add('show');
            feedbackEl.innerHTML = `<i class="fa-solid fa-circle-exclamation me-1"></i> ${message}`;
        }
    }

    // Attach Live Validation Listeners to all form elements
    const forms = document.querySelectorAll('form');
    forms.forEach(form => {
        const inputs = form.querySelectorAll('input:not([type="hidden"]):not([readonly]), select, textarea');

        inputs.forEach(input => {
            // Live validation on blur & input
            input.addEventListener('blur', () => validateField(input));
            input.addEventListener('input', () => {
                if (input.classList.contains('is-invalid') || input.classList.contains('is-valid')) {
                    validateField(input);
                }
                // Handle live password match check
                if (input.id === 'password' || input.id === 'confirm_password') {
                    const confirmField = document.getElementById('confirm_password');
                    if (confirmField && confirmField.value) {
                        validateField(confirmField);
                    }
                }
                // Password strength meter
                if (input.type === 'password' && input.id === 'password') {
                    updatePasswordStrength(input);
                }
            });
        });

        // Form Submit Interception
        form.addEventListener('submit', (e) => {
            let formValid = true;
            let firstInvalidField = null;

            inputs.forEach(input => {
                const isInputValid = validateField(input);
                if (!isInputValid) {
                    formValid = false;
                    if (!firstInvalidField) firstInvalidField = input;
                }
            });

            if (!formValid) {
                e.preventDefault();
                e.stopPropagation();

                if (firstInvalidField) {
                    firstInvalidField.focus();
                }

                if (window.Toast) {
                    window.Toast.error('Please fix all highlighted errors before submitting.', 'Validation Failed');
                }
            }
        });
    });

    function updatePasswordStrength(passwordInput) {
        const val = passwordInput.value;
        let meterFill = passwordInput.parentNode.querySelector('.password-strength-fill');
        
        if (!meterFill) {
            const meterBar = document.createElement('div');
            meterBar.className = 'password-strength-bar';
            meterFill = document.createElement('div');
            meterFill.className = 'password-strength-fill';
            meterBar.appendChild(meterFill);
            passwordInput.parentNode.appendChild(meterBar);
        }

        if (!val) {
            meterFill.style.width = '0%';
            return;
        }

        let score = 0;
        if (val.length >= 8) score += 25;
        if (/[A-Z]/.test(val)) score += 25;
        if (/[0-9]/.test(val)) score += 25;
        if (/[^A-Za-z0-9]/.test(val)) score += 25;

        meterFill.style.width = score + '%';

        if (score <= 25) {
            meterFill.style.backgroundColor = '#f43f5e';
        } else if (score <= 50) {
            meterFill.style.backgroundColor = '#f59e0b';
        } else if (score <= 75) {
            meterFill.style.backgroundColor = '#3b82f6';
        } else {
            meterFill.style.backgroundColor = '#10b981';
        }
    }
});
