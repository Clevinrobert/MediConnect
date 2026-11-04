# MediConnect Frontend Architecture

The frontend layer is built with **Django Templates**, semantic **HTML5**, modern **CSS3**, and vanilla **JavaScript**, providing a lightweight, accessible, and responsive user experience designed for hospital staff and patients across desktop, tablet, and mobile devices.

---

## Directory Layout

```
frontend/
├── templates/
│   ├── base.html              # Root layout template with navbar, alert system, and footer
│   ├── auth/
│   │   ├── login.html         # Login interface (supports username or email)
│   │   └── register.html      # Patient self-registration form
│   ├── patient/
│   │   └── dashboard.html     # Patient portal placeholder
│   ├── doctor/
│   │   └── dashboard.html     # Doctor consultation dashboard placeholder
│   └── admin/
│       └── dashboard.html     # Hospital administration dashboard placeholder
├── static/
│   ├── css/
│   │   └── style.css          # Healthcare design system (variables, responsive layout, cards)
│   ├── js/
│   │   └── main.js            # Mobile navigation, dismissible alerts, client helpers
│   └── images/                # Static assets and icons
└── README.md
```

---

## Design System Guidelines

- **Primary Brand Color**: Professional Hospital Blue (`#0284c7`, hover `#0369a1`).
- **Surface & Backgrounds**: Crisp white card surfaces (`#ffffff`) over light gray page body (`#f8fafc`).
- **Typography**: Clean system font stack (`'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif`).
- **Accessibility**: High-contrast ratios, focus outlines, explicit form labels, and dismissible alert banners.
- **Responsiveness**: Pure CSS media queries (`max-width: 768px`) with adaptive flexbox and grid layouts.

---

## Template Extension Convention

All frontend pages must extend `base.html`:

```html
{% extends "base.html" %}

{% block title %}Page Title | MediConnect{% endblock %}

{% block content %}
<div class="card">
    <h1 class="card-title">Section Heading</h1>
    <!-- Page Body -->
</div>
{% endblock %}
```

