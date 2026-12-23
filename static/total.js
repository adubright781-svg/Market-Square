// Shows the order total as the buyer changes quantity or delivery.
const total = document.getElementById('total');
if (total) {
  const form = total.closest('form');
  const update = () => {
    const fee = form.elements.method.value === 'Delivery' ? Number(total.dataset.fee) : 0;
    const sum = Number(total.dataset.price) * Number(form.elements.quantity.value || 0) + fee;
    total.textContent = 'Total to pay: GH₵' + sum.toFixed(2);
  };
  form.addEventListener('input', update);
  update();
}
