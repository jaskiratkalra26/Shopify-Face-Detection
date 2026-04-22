const API_BASE_URL = "http://localhost:8000";

export const detectFace = async (imageBlob, angle = "front", params = {}) => {
  const formData = new FormData();
  formData.append("image", imageBlob, "capture.jpg");

  const searchParams = new URLSearchParams({
    angle,
    ...(params || {}),
  });

  const response = await fetch(`${API_BASE_URL}/detect?${searchParams}`, {
    method: "POST",
    body: formData,
  });

  if (!response.ok) {
    throw new Error("Face detection failed");
  }

  return response.json();
};
