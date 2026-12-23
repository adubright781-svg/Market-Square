// Shrinks phone photos before upload so they fit the server's size limit.
const input = document.querySelector('input[name=photo]');
input?.addEventListener('change', async () => {
  const file = input.files[0], button = input.form.querySelector('button');
  if (!file) return;
  button.disabled = true;
  try {
    const bitmap = await createImageBitmap(file);
    const scale = Math.min(1, 1000 / Math.max(bitmap.width, bitmap.height));
    const canvas = document.createElement('canvas');
    canvas.width = bitmap.width * scale; canvas.height = bitmap.height * scale;
    canvas.getContext('2d').drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise(done => canvas.toBlob(done, 'image/jpeg', 0.8));
    const data = new DataTransfer();
    data.items.add(new File([blob], 'photo.jpg', { type: 'image/jpeg' }));
    input.files = data.files;
  } catch (e) { /* keep the original; the server checks it */ }
  button.disabled = false;
});
