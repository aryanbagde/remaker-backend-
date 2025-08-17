import requests
import base64
from io import BytesIO
from PIL import Image
import matplotlib.pyplot as plt

BACKEND_URL = 'http://127.0.0.1:5000'
TARGET_IMAGE_PATH = r'C:\Users\lenovo\OneDrive\Desktop\Face swap\Anushka Sen\Screenshot 2025-07-14 213054.png'
SWAP_IMAGE_PATH = r'C:\Users\lenovo\OneDrive\Desktop\Face swap\Preity Zinta\Screenshot 2025-07-06 164237.png'
OUTPUT_IMAGE_PATH = 'swapped_multi.jpg'

def main():
    # Step 1: Detect faces
    try:
        with open(TARGET_IMAGE_PATH, 'rb') as img:
            response = requests.post(f'{BACKEND_URL}/detect-faces', files={'target_image': img})
    except Exception as e:
        print(f"Failed to connect to backend: {e}")
        return
    if response.status_code != 200:
        print(f"Error detecting faces: {response.status_code} {response.text}")
        return
    try:
        faces = response.json().get('faces', [])
    except Exception as e:
        print(f"Failed to parse response: {e}\nRaw response: {response.text}")
        return
    if not faces:
        print("No faces detected.")
        return
    print(f"Detected {len(faces)} face(s).")
    # Step 2: Show faces and get user selection
    try:
        fig, axs = plt.subplots(1, len(faces), figsize=(3*len(faces), 3))
        if len(faces) == 1:
            axs = [axs]
        for i, face in enumerate(faces):
            img_data = base64.b64decode(face['thumbnail'])
            img = Image.open(BytesIO(img_data))
            axs[i].imshow(img)
            axs[i].set_title(f"Face {i}")
            axs[i].axis('off')
        plt.show()
    except Exception as e:
        print(f"Error displaying face thumbnails: {e}")
        return
    selected = input(f"Enter indices of faces to swap (comma-separated, e.g. 0,2): ")
    selected_indices = [int(idx.strip()) for idx in selected.split(',') if idx.strip().isdigit()]
    if not selected_indices:
        print("No valid indices selected. Exiting.")
        return
    # Step 3: Perform multi-face swap
    try:
        with open(TARGET_IMAGE_PATH, 'rb') as target_img, open(SWAP_IMAGE_PATH, 'rb') as swap_img:
            data = [('selected_indices[]', idx) for idx in selected_indices]
            response = requests.post(
                f'{BACKEND_URL}/multi-face-swap',
                files={
                    'target_image': target_img,
                    'swap_image': swap_img
                },
                data=data
            )
    except Exception as e:
        print(f"Failed to connect to backend for swap: {e}")
        return
    if response.status_code == 200:
        with open(OUTPUT_IMAGE_PATH, 'wb') as f:
            f.write(response.content)
        print(f"Swapped image saved as {OUTPUT_IMAGE_PATH}")
    else:
        print(f"Error during swap: {response.status_code} {response.text}")

if __name__ == '__main__':
    main()