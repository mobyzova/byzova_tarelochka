(function() {
    'use strict';
    
    const hamburger = document.getElementById('hamburger');
    const sidebar = document.getElementById('sidebar');
    const overlay = document.getElementById('sidebarOverlay');

    if (hamburger && sidebar && overlay) {
        function openMenu() {
            sidebar.classList.add('is-open');
            overlay.style.display = 'block';
            hamburger.classList.add('is-active');
            setTimeout(() => overlay.classList.add('is-visible'), 10);
        }

        function closeMenu() {
            sidebar.classList.remove('is-open');
            overlay.classList.remove('is-visible');
            hamburger.classList.remove('is-active');
            setTimeout(() => overlay.style.display = 'none', 300);
        }

        hamburger.addEventListener('click', () => {
            sidebar.classList.contains('is-open') ? closeMenu() : openMenu();
        });
        overlay.addEventListener('click', closeMenu);
    }

    const revealElements = document.querySelectorAll('.reveal');
    if ('IntersectionObserver' in window) {
        const observer = new IntersectionObserver((entries) => {
            entries.forEach(entry => {
                if (entry.isIntersecting) {
                    entry.target.classList.add('is-visible');
                    observer.unobserve(entry.target);
                }
            });
        }, { threshold: 0.12 });
        revealElements.forEach(el => observer.observe(el));
    } else {
        revealElements.forEach(el => el.classList.add('is-visible'));
    }

    document.querySelectorAll('a[href^="#"]').forEach(anchor => {
        anchor.addEventListener('click', function(e) {
            const target = document.querySelector(this.getAttribute('href'));
            if (target) {
                e.preventDefault();
                target.scrollIntoView({ behavior: 'smooth', block: 'start' });
            }
        });
    });
})();

async function updateSidebarStats() {
    try {
        const response = await fetch('/api/diet_stats');
        const data = await response.json();

        const sidebarCalories = document.getElementById('sidebarCalories');
        const sidebarMeals = document.getElementById('sidebarMeals');
        const previewCalories = document.getElementById('previewCalories');
        const previewMeals = document.getElementById('previewMeals');
        const previewProtein = document.getElementById('previewProtein');

        if (sidebarCalories) sidebarCalories.textContent = data.total_calories || 0;
        if (sidebarMeals) sidebarMeals.textContent = data.total_meals || 0;
        if (previewCalories) previewCalories.textContent = data.total_calories || 0;
        if (previewMeals) previewMeals.textContent = data.total_meals || 0;
        if (previewProtein) previewProtein.textContent = data.total_protein || 0;

        const circle = document.getElementById('caloriesCircle');
        if (circle && data.daily_goals && data.daily_goals.calories > 0) {
            const percent = Math.min(100, (data.total_calories / data.daily_goals.calories) * 100);
            const circumference = 2 * Math.PI * 45;
            const dashoffset = circumference - (percent / 100) * circumference;
            circle.style.strokeDasharray = circumference;
            circle.style.strokeDashoffset = dashoffset;
        }
    } catch (error) {
        console.error('Error updating stats:', error);
    }
}

document.addEventListener('DOMContentLoaded', updateSidebarStats);