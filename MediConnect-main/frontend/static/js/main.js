/**
 * MediConnect Healthcare Portal Scripts
 * Meditech Visual System UI interactions, active navigation, and modal controllers
 */

function openModal(id) {
    const m = document.getElementById(id);
    if (m) {
        m.style.display = 'flex';
        document.body.style.overflow = 'hidden';
    }
}

function closeModal(id) {
    const m = document.getElementById(id);
    if (m) {
        m.style.display = 'none';
        document.body.style.overflow = '';
    }
}

window.openModal = openModal;
window.closeModal = closeModal;

document.addEventListener('DOMContentLoaded', () => {
    // 1. Sidebar Toggle (Desktop Collapse & Mobile Drawer)
    const sidebarToggle = document.getElementById('sidebarToggle');
    const appSidebar = document.getElementById('appSidebar');
    const appLayout = document.querySelector('.app-layout');

    if (sidebarToggle) {
        sidebarToggle.addEventListener('click', (e) => {
            e.stopPropagation();
            if (window.innerWidth > 992) {
                // Desktop: Toggle collapsed state
                if (appLayout) {
                    appLayout.classList.toggle('sidebar-collapsed');
                }
            } else {
                // Mobile: Toggle slide-in drawer
                if (appSidebar) {
                    appSidebar.classList.toggle('sidebar-open');
                }
            }
        });
    }

    // Close mobile sidebar on click outside
    document.addEventListener('click', (e) => {
        if (window.innerWidth <= 992 && appSidebar && appSidebar.classList.contains('sidebar-open')) {
            if (!appSidebar.contains(e.target) && e.target !== sidebarToggle && !sidebarToggle.contains(e.target)) {
                appSidebar.classList.remove('sidebar-open');
            }
        }
    });

    // 2. User Profile Dropdown Menu
    const userProfileBtn = document.getElementById('userProfileBtn');
    const userProfileMenu = document.getElementById('userProfileMenu');

    if (userProfileBtn && userProfileMenu) {
        userProfileBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            const isOpen = userProfileMenu.style.display === 'block';
            userProfileMenu.style.display = isOpen ? 'none' : 'block';
            userProfileBtn.setAttribute('aria-expanded', !isOpen);
        });

        // Close dropdown when clicking outside
        document.addEventListener('click', (e) => {
            if (!userProfileBtn.contains(e.target) && !userProfileMenu.contains(e.target)) {
                userProfileMenu.style.display = 'none';
                userProfileBtn.setAttribute('aria-expanded', 'false');
            }
        });
    }

    // 3. Dismissible Alerts
    const alertCloses = document.querySelectorAll('.alert-close');
    alertCloses.forEach(btn => {
        btn.addEventListener('click', (e) => {
            const alertBox = e.target.closest('.alert');
            if (alertBox) {
                alertBox.style.opacity = '0';
                setTimeout(() => alertBox.remove(), 200);
            }
        });
    });

    // 3. Auto-dismiss success alerts after 6 seconds
    const successAlerts = document.querySelectorAll('.alert-success');
    successAlerts.forEach(alert => {
        setTimeout(() => {
            alert.style.transition = 'opacity 0.5s ease';
            alert.style.opacity = '0';
            setTimeout(() => alert.remove(), 500);
        }, 6000);
    });

    // 4. Highlight active navigation item
    const currentPath = window.location.pathname;
    const links = document.querySelectorAll('.nav-item a, .nav-link');
    links.forEach(link => {
        const href = link.getAttribute('href');
        if (href && (href === currentPath || (href !== '/' && currentPath.startsWith(href)))) {
            link.classList.add('active');
        }
    });

    // 5. Multi-Tab Dynamic CSRF Token Synchronizer
    function getActiveCsrfToken() {
        if (document.cookie && document.cookie !== '') {
            const cookies = document.cookie.split(';');
            for (let i = 0; i < cookies.length; i++) {
                const cookie = cookies[i].trim();
                if (cookie.startsWith('csrftoken=')) {
                    return decodeURIComponent(cookie.substring(10));
                }
            }
        }
        return null;
    }

    // Automatically synchronize form hidden csrfmiddlewaretoken before submit
    document.addEventListener('submit', function(e) {
        const form = e.target;
        if (form && form.method && form.method.toUpperCase() === 'POST') {
            const activeToken = getActiveCsrfToken();
            if (activeToken) {
                const csrfInput = form.querySelector('input[name="csrfmiddlewaretoken"]');
                if (csrfInput && csrfInput.value !== activeToken) {
                    csrfInput.value = activeToken;
                }
            }
        }
    }, true);
});
