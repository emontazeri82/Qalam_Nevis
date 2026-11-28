
document.addEventListener("DOMContentLoaded", () => {
  const input = document.getElementById("featured_image");
  const preview = document.getElementById("image-preview");
  const previewContainer = document.getElementById("image-preview-container");
  const uploadArea = document.getElementById("image-upload-area");
  const changeButton = document.getElementById("change-image-button");

  if (!input || !preview || !previewContainer || !uploadArea || !changeButton) {
    return;
  }

  input.addEventListener("change", () => {
    const file = input.files?.[0];

    if (!file) return;

    const allowedTypes = ["image/jpeg", "image/png", "image/webp"];

    if (!allowedTypes.includes(file.type)) {
      alert("Please select a JPG, PNG, or WEBP image.");
      input.value = "";
      return;
    }

    const reader = new FileReader();

    reader.onload = () => {
      preview.src = reader.result;

      previewContainer.classList.remove("hidden");

      uploadArea.classList.add("hidden");
      uploadArea.classList.remove("flex");

      changeButton.classList.remove("hidden");
      changeButton.classList.add("inline-flex");
    };

    reader.readAsDataURL(file);
  });
});
