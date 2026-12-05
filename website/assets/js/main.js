/* Zynu-Websearch — Website Interactions */

document.addEventListener('DOMContentLoaded', function() {
  initTabs();
  initSmoothScroll();
  initActiveNav();
});

function initTabs() {
  const tabNav = document.querySelector('.tab-nav');
  if (!tabNav) return;

  const buttons = tabNav.querySelectorAll('.tab-btn');
  const panels = document.querySelectorAll('.tab-panel');

  buttons.forEach(btn => {
    btn.addEventListener('click', function() {
      const target = this.dataset.tab;

      buttons.forEach(b => {
        b.classList.remove('active');
        b.setAttribute('aria-selected', 'false');
      });
      this.classList.add('active');
      this.setAttribute('aria-selected', 'true');

      panels.forEach(p => {
        p.classList.remove('active');
        p.hidden = true;
      });
      const activePanel = document.getElementById(target);
      if (activePanel) {
        activePanel.classList.add('active');
        activePanel.hidden = false;
      }
    });
  });
}

function initSmoothScroll() {
  document.querySelectorAll('a[href^="#"]').forEach(anchor => {
    anchor.addEventListener('click', function(e) {
      const targetId = this.getAttribute('href');
      if (targetId === '#') return;

      const target = document.querySelector(targetId);
      if (target) {
        e.preventDefault();
        const header = document.querySelector('.site-header');
        const headerHeight = header ? header.offsetHeight : 0;
        const targetPosition = target.getBoundingClientRect().top + window.pageYOffset - headerHeight - 24;

        window.scrollTo({
          top: targetPosition,
          behavior: 'smooth'
        });

        target.focus({ preventScroll: true });
      }
    });
  });
}

function initActiveNav() {
  const currentPath = window.location.pathname;
  const navLinks = document.querySelectorAll('.nav-link, .docs-nav-link');

  navLinks.forEach(link => {
    const href = link.getAttribute('href');
    if (href && currentPath === href) {
      link.classList.add('active');
    } else if (href && currentPath.startsWith(href) && href !== '/') {
      link.classList.add('active');
    }
  });
}

/* Keyboard navigation for tabs */
document.addEventListener('keydown', function(e) {
  if (e.target.classList.contains('tab-btn')) {
    const buttons = Array.from(document.querySelectorAll('.tab-btn'));
    const currentIndex = buttons.indexOf(e.target);

    let nextIndex;
    if (e.key === 'ArrowRight') {
      nextIndex = (currentIndex + 1) % buttons.length;
    } else if (e.key === 'ArrowLeft') {
      nextIndex = (currentIndex - 1 + buttons.length) % buttons.length;
    } else if (e.key === 'Home') {
      nextIndex = 0;
    } else if (e.key === 'End') {
      nextIndex = buttons.length - 1;
    } else {
      return;
    }

    e.preventDefault();
    buttons[nextIndex].focus();
    buttons[nextIndex].click();
  }
});
