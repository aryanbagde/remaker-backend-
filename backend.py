from flask import Flask, request, send_file, jsonify
import requests
import tempfile
import time
from PIL import Image
import io
import base64
import os
import zipfile

app = Flask(__name__)

REMAKER_API_URL = 'https://developer.remaker.ai/api/remaker/v1/face-swap/create-job'
REMAKER_API_TOKEN = 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpZCI6MjI0NDk3NzAsInByb2R1Y3RfY29kZSI6IjA2NzAwMyIsInRpbWUiOjE3NTM1OTI4MTR9.2hbQqijlnPBZtKuH8Q2mQJ-2cH-4rANirpA6gY1SNyc'  # Replace with your actual token
REMAKER_JOB_URL = 'https://developer.remaker.ai/api/remaker/v1/face-swap/{}'

# Helper function to poll for job completion
def poll_remaker_job(job_id, token, poll_interval=3, max_attempts=40):
    url = REMAKER_JOB_URL.format(job_id)
    headers = {
        'accept': 'application/json',
        'Authorization': token,
    }
    for _ in range(max_attempts):
        response = requests.get(url, headers=headers)
        if response.status_code != 200:
            return None, response.text
        data = response.json()
        result = data.get('result', {})
        if result is None:
            message = data.get('message', {}).get('en', '')
            if 'in progress' in message.lower():
                time.sleep(poll_interval)
                continue
            return None, f"API error or invalid response: {data}"
        output_urls = result.get('output_image_url', [])
        if output_urls:
            return output_urls[0], None
        time.sleep(poll_interval)
    return None, 'Timeout waiting for job completion'

# --- New: Remaker face-detect endpoints ---
REMAKER_FACE_DETECT_CREATE_URL = 'https://developer.remaker.ai/api/remaker/v1/face-detect/create-detect'
REMAKER_FACE_DETECT_RESULT_URL = 'https://developer.remaker.ai/api/remaker/v1/face-detect/face-detect/{}'

# Helper: Poll for face-detect job completion

def poll_remaker_face_detect_job(job_id, token, poll_interval=2, max_attempts=30):
    url = REMAKER_FACE_DETECT_RESULT_URL.format(job_id)
    headers = {
        'accept': 'application/json',
        'Authorization': token,
    }
    for _ in range(max_attempts):
        response = requests.get(url, headers=headers)
        if response.status_code != 200:
            return None, response.text
        data = response.json()
        result = data.get('result', {})
        if result is None or 'output_image_url' not in result:
            time.sleep(poll_interval)
            continue
        return result, None
    return None, 'Timeout waiting for face-detect job completion'

@app.route('/face-swap', methods=['POST'])
def face_swap():
    if 'target_image' not in request.files or 'swap_image' not in request.files:
        return jsonify({'error': 'Both target_image and swap_image are required.'}), 400

    target_image = request.files['target_image']
    swap_image = request.files['swap_image']

    files = {
        'target_image': (target_image.filename, target_image.stream, target_image.mimetype),
        'swap_image': (swap_image.filename, swap_image.stream, swap_image.mimetype)
    }
    headers = {
        'accept': 'application/json',
        'Authorization': REMAKER_API_TOKEN,
    }

    # Step 1: Create job
    response = requests.post(REMAKER_API_URL, headers=headers, files=files)
    if response.status_code != 200:
        return jsonify({'error': 'Remaker API error', 'details': response.text}), 500

    data = response.json()
    result = data.get('result')
    if not result or not isinstance(result, dict):
        return jsonify({'error': 'No valid result in Remaker API response', 'details': data}), 500
    job_id = result.get('job_id')
    if not job_id:
        return jsonify({'error': 'No job_id in Remaker API response', 'details': data}), 500

    # Step 2: Poll for result
    output_url, error = poll_remaker_job(job_id, REMAKER_API_TOKEN)
    if not output_url:
        return jsonify({'error': 'Failed to get output image', 'details': error}), 202

    # Step 3: Download the resulting image
    img_response = requests.get(output_url)
    if img_response.status_code != 200:
        return jsonify({'error': 'Failed to download swapped image'}), 500

    # Save to a temporary file and send it back
    with tempfile.NamedTemporaryFile(delete=False, suffix='.jpg') as tmp:
        tmp.write(img_response.content)
        tmp_path = tmp.name

    return send_file(tmp_path, mimetype='image/jpeg', as_attachment=True, download_name='swapped.jpg')

@app.route('/detect-faces', methods=['POST'])
def detect_faces():
    if 'target_image' not in request.files:
        return jsonify({'error': 'target_image is required.'}), 400
    target_image = request.files['target_image']
    with tempfile.NamedTemporaryFile(delete=False, suffix='.jpg') as tmp:
        target_image.save(tmp)
        target_path = tmp.name
    # Step 1: Call Remaker face-detect
    with open(target_path, 'rb') as imgf:
        files = {'target_image': imgf}
        headers = {
            'accept': 'application/json',
            'Authorization': REMAKER_API_TOKEN,
        }
        response = requests.post(REMAKER_FACE_DETECT_CREATE_URL, headers=headers, files=files)
    if response.status_code != 200:
        return jsonify({'error': 'Remaker face-detect API error', 'details': response.text}), 500
    data = response.json()
    job_id = data.get('result', {}).get('job_id')
    if not job_id:
        return jsonify({'error': 'No job_id in Remaker face-detect response', 'details': data}), 500
    # Step 2: Poll for result
    result, error = poll_remaker_face_detect_job(job_id, REMAKER_API_TOKEN)
    if not result:
        return jsonify({'error': 'Failed to get face-detect result', 'details': error}), 202
    face_coords = result['output_image_url'][0]  # List of [x1, y1, x2, y2] for each face
    # Step 3: Return face coordinates and thumbnails
    img = Image.open(target_path)
    faces = []
    for i, coords in enumerate(face_coords):
        x1, y1, x2, y2 = map(int, coords)
        face = img.crop((x1, y1, x2, y2))
        buffered = io.BytesIO()
        face.save(buffered, format="PNG")
        face_b64 = base64.b64encode(buffered.getvalue()).decode()
        faces.append({
            'index': i,
            'coords': coords,
            'thumbnail': face_b64
        })
    os.remove(target_path)
    return jsonify({'faces': faces})

# --- Multi-face swap endpoint ---
@app.route('/multi-face-swap', methods=['POST'])
def multi_face_swap():
    if 'target_image' not in request.files or 'swap_image' not in request.files:
        return jsonify({'error': 'Both target_image and swap_image are required.'}), 400
    selected_indices = request.form.getlist('selected_indices[]', type=int)
    if not selected_indices:
        return jsonify({'error': 'selected_indices[] is required (list of face indices).'}), 400
    target_image = request.files['target_image']
    swap_image = request.files['swap_image']
    with tempfile.NamedTemporaryFile(delete=False, suffix='.jpg') as tmp1, tempfile.NamedTemporaryFile(delete=False, suffix='.jpg') as tmp2:
        target_image.save(tmp1)
        swap_image.save(tmp2)
        target_path = tmp1.name
        swap_path = tmp2.name
    # Detect faces in target image to get coordinates
    with open(target_path, 'rb') as imgf:
        files = {'target_image': imgf}
        headers = {
            'accept': 'application/json',
            'Authorization': REMAKER_API_TOKEN,
        }
        response = requests.post(REMAKER_FACE_DETECT_CREATE_URL, headers=headers, files=files)
    if response.status_code != 200:
        return jsonify({'error': 'Remaker face-detect API error', 'details': response.text}), 500
    data = response.json()
    job_id = data.get('result', {}).get('job_id')
    if not job_id:
        return jsonify({'error': 'No job_id in Remaker face-detect response', 'details': data}), 500
    result, error = poll_remaker_face_detect_job(job_id, REMAKER_API_TOKEN)
    if not result:
        return jsonify({'error': 'Failed to get face-detect result', 'details': error}), 202
    face_coords = result['output_image_url'][0]
    # Cut only selected faces from swap image
    img = Image.open(swap_path)
    face_files = []
    face_dir = tempfile.mkdtemp()
    for i in selected_indices:
        coords = face_coords[i]
        x1, y1, x2, y2 = map(int, coords)
        face = img.crop((x1, y1, x2, y2))
        face_file = os.path.join(face_dir, f"face_{i+1}.png")
        face.save(face_file)
        face_files.append(face_file)
    # Zip the faces
    zip_path = os.path.join(face_dir, 'faces.zip')
    with zipfile.ZipFile(zip_path, 'w') as zipf:
        for file in face_files:
            zipf.write(file, arcname=os.path.basename(file))
    # Call Remaker multi-face swap API
    url = 'https://developer.remaker.ai/api/remaker/v1/face-detect/create-swap'
    with open(target_path, 'rb') as target_img, open(zip_path, 'rb') as zip_file:
        files = {
            'target_image': target_img,
            'model_face': zip_file
        }
        headers = {
            'accept': 'application/json',
            'Authorization': REMAKER_API_TOKEN,
        }
        response = requests.post(url, headers=headers, files=files)
    if response.status_code != 200:
        return jsonify({'error': 'Remaker create-swap API error', 'details': response.text}), 500
    data = response.json()
    job_id = data.get('result', {}).get('job_id')
    if not job_id:
        return jsonify({'error': 'No job_id in Remaker create-swap response', 'details': data}), 500
    # Poll for swap result
    swap_result, error = poll_remaker_face_detect_job(job_id, REMAKER_API_TOKEN)
    if not swap_result:
        return jsonify({'error': 'Failed to get swap result', 'details': error}), 202
    output_urls = swap_result.get('output_image_url', [])
    if not output_urls:
        return jsonify({'error': 'No output image from swap API'}), 202
    output_url = output_urls[0]
    img_response = requests.get(output_url)
    if img_response.status_code != 200:
        return jsonify({'error': 'Failed to download swapped image'}), 500
    with tempfile.NamedTemporaryFile(delete=False, suffix='.jpg') as tmp:
        tmp.write(img_response.content)
        tmp_path = tmp.name
    # Clean up temp files
    try:
        os.remove(target_path)
        os.remove(swap_path)
        for f in face_files:
            os.remove(f)
        os.remove(zip_path)
        os.rmdir(face_dir)
    except Exception:
        pass
    return send_file(tmp_path, mimetype='image/jpeg', as_attachment=True, download_name='swapped_multi.jpg')

if __name__ == '__main__':
    app.run(debug=True)
