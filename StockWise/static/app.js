document.addEventListener('DOMContentLoaded', () => {
  document.querySelectorAll('.nav-toggle').forEach(button => {
    button.addEventListener('click', () => {
      const group = button.closest('.nav-group');
      const submenu = group.querySelector('.submenu');
      const open = !group.classList.contains('expanded');
      group.classList.toggle('expanded', open);
      button.setAttribute('aria-expanded', String(open));
      submenu.hidden = !open;
    });
  });
  const mobile = document.getElementById('mobileMenu');
  const sidebar = document.getElementById('sidebar');
  if (mobile && sidebar) mobile.addEventListener('click', () => sidebar.classList.toggle('mobile-open'));
});
