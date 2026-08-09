/**
 * Modern Banking Toast Notification Engine (Powered by SweetAlert2)
 * Renders high-contrast, top-center floating toast popups with progress bar, icons, and slide-down animations.
 */
window.Toast = (function() {

    const SwalToast = Swal.mixin({
        toast: true,
        position: 'top',
        showConfirmButton: false,
        showCloseButton: true,
        timer: 4000,
        timerProgressBar: true,
        customClass: {
            container: 'custom-swal-toast-container',
            popup: 'custom-swal-toast-popup',
            title: 'custom-swal-toast-title',
            htmlContainer: 'custom-swal-toast-text',
            closeButton: 'custom-swal-toast-close'
        },
        didOpen: (toast) => {
            toast.addEventListener('mouseenter', Swal.stopTimer);
            toast.addEventListener('mouseleave', Swal.resumeTimer);
        }
    });

    const defaultTitles = {
        success: 'Success',
        error: 'Error',
        warning: 'Warning',
        info: 'Information'
    };

    function show(type, message, title) {
        let swalType = 'info';
        const raw = (type || 'info').toLowerCase();

        if (raw.includes('error') || raw.includes('danger')) {
            swalType = 'error';
        } else if (raw.includes('success')) {
            swalType = 'success';
        } else if (raw.includes('warn')) {
            swalType = 'warning';
        }

        const toastTitle = title || defaultTitles[swalType] || 'Notice';

        SwalToast.fire({
            icon: swalType,
            title: toastTitle,
            text: message || ''
        });
    }

    // Automatically Process Django Flash Messages from JSON store on Page Load
    document.addEventListener('DOMContentLoaded', () => {
        const jsonStore = document.getElementById('django-messages-json');
        if (jsonStore) {
            try {
                const messages = JSON.parse(jsonStore.textContent || '[]');
                messages.forEach((msg, idx) => {
                    setTimeout(() => {
                        show(msg.tags, msg.text);
                    }, idx * 300);
                });
            } catch (e) {
                console.error('Failed to parse Django messages JSON:', e);
            }
        }
    });

    return {
        show: (type, message, title) => show(type, message, title),
        success: (msg, title) => show('success', msg, title),
        error: (msg, title) => show('error', msg, title),
        warning: (msg, title) => show('warning', msg, title),
        info: (msg, title) => show('info', msg, title)
    };
})();
