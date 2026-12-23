// Stops a double tap from sending the same form twice.
document.addEventListener('submit', event => {
  if (event.target.dataset.sent) event.preventDefault();
  else event.target.dataset.sent = '1';
});
// Allow sending again when the page is restored with the Back button.
addEventListener('pageshow', () => document.querySelectorAll('form').forEach(form => delete form.dataset.sent));
