import requests
import os
import time

# Folder containing target images
TARGET_IMAGE_FOLDER = r'C:\Users\lenovo\OneDrive\Desktop\Face swap\time and travel(girl)'
SWAP_IMAGE_PATH = r'C:\Users\lenovo\OneDrive\Desktop\Face swap\Screenshot 2025-08-17 100819.png'

# The URL of your running backend
BACKEND_URL = 'http://127.0.0.1:5000/face-swap'

# Output folder for swapped images
OUTPUT_FOLDER = r'C:\Users\lenovo\OneDrive\Desktop\Face swap\swapped_results'

def main():
    os.makedirs(OUTPUT_FOLDER, exist_ok=True)
    image_files = [f for f in os.listdir(TARGET_IMAGE_FOLDER) if f.lower().endswith(('.png', '.jpg', '.jpeg'))]
    total = len(image_files)
    for idx, filename in enumerate(image_files, 1):
        target_image_path = os.path.join(TARGET_IMAGE_FOLDER, filename)
        files = {
            'target_image': open(target_image_path, 'rb'),
            'swap_image': open(SWAP_IMAGE_PATH, 'rb')
        }
        print(f'[{idx}/{total}] Swapping {filename}...')
        try:
            response = requests.post(BACKEND_URL, files=files)
            if response.status_code == 200:
                output_path = os.path.join(OUTPUT_FOLDER, f'swapped_{filename}')
                with open(output_path, 'wb') as f:
                    f.write(response.content)
                print(f'    Saved as {output_path}')
            else:
                print(f'    Error for {filename}:', response.status_code, response.text)
        finally:
            files['target_image'].close()
            files['swap_image'].close()
        # Optional: wait a bit between requests if needed
        # time.sleep(1)

if __name__ == '__main__':
    main()