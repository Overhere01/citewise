# Computer vision tools installed locally

Dec 17, 2026. MacBook Pro, Apple M5 Pro, 64 GB memory, macOS 26.6.

How the environment was set up, and how to rebuild it, is in [setup-plan.md](setup-plan.md#optional-computer-vision-environment).

## Python libraries: shared venv `~/.venvs/cv`

Python 3.12. Switch to it with `cv-venv` (an alias in `~/.zshrc`) and leave it with `deactivate`. Every library below imported without errors on Dec 17, 2026.

| Area | Library | Version |
| --- | --- | --- |
| Image processing | OpenCV (full build with contrib modules) | 5.1.0 |
| | scikit-image | 0.26.0 |
| | Pillow | 13.0.0 |
| | pyvips | 3.2.0 |
| Deep learning | PyTorch (uses the GPU through Metal) | 2.16.0 |
| | torchvision | 0.29.2 |
| | TensorFlow | 2.22.0 |
| | transformers | 5.27.1 |
| | timm | 1.0.32 |
| | kornia | 0.9.2 |
| | ONNX Runtime | 1.32.0 |
| Apple-native | MLX | 0.32.5 |
| | mlx-vlm | 0.8.5 |
| | coremltools | 9.0 |
| Detection and segmentation | ultralytics (YOLO) | 8.4.245 |
| | supervision | 0.34.0 |
| | rembg | 2.0.93 |
| OCR and documents | pytesseract | 0.3.13 |
| | EasyOCR | 1.7.2 |
| | RapidOCR (`rapidocr-onnxruntime`) | 1.4.4 |
| | docTR (`python-doctr`) | 1.2.0 |
| | PaddleOCR | 2.10.0 |
| | PaddlePaddle | 3.3.1 |
| | Docling | 2.159.1 |
| Faces and poses | MediaPipe | 1.4.0 |
| | InsightFace | 2.2 |
| | DeepFace | 0.0.106 |
| 3D | open3d | 0.20.0 |
| | trimesh | 5.2.5 |
| Video | PyAV (`av`) | 19.1.0 |
| | moviepy | 1.0.3 |
| Augmentation | albumentations | 2.0.8 |

The venv also holds `opencv-python`, `opencv-python-headless` and `opencv-contrib-python-headless`, which other libraries require. They share one `cv2` folder, and the full contrib build's files are the ones in use.

## Command-line programs (Homebrew)

| Program | Version | Use |
| --- | --- | --- |
| ffmpeg | 9.1 | Video and image conversion, frame extraction |
| tesseract | 5.5.5 | OCR engine that pytesseract calls |
| tesseract-lang | 4.1.0 | 162 OCR languages and scripts (686 MB) |
| libusb | 1.0.30 | Library open3d needs to load |

## Vision models

These models describe images, answer questions about them and read text in them. They don't give precise detection boxes or segmentation masks. Each was tested on Dec 17, 2026 with the same generated image: a red circle on the left, a blue square on the right and the text "CV TEST 42".

| Model | App | Size | Parameters | Result |
| --- | --- | --- | --- | --- |
| `google/gemma-4-31b` | LM Studio | 18 GB | 31B | Correct |
| `qwen4:latest` | Ollama | 35 GB | 56.8B (mixture of experts) | Correct |
| `mistral-small3.2:latest` | Ollama | 15 GB | 24B | Correct |
| `mistral-small3.2:ctx16k` | Ollama | 15 GB | 24B | Correct |
| `gemma3:27b` | Ollama | 17 GB | 27B | Shapes and text correct; described a border that isn't there |
| `judge-gemma3-27b:ctx16k` | Ollama | 17 GB | 27B | Same as `gemma3:27b` |
| `gemma4:e2b` | Ollama | 7.5 GB | 5.2B | Text correct; called the circle a square |

The two `:ctx16k` models are local variants with the same weights as the model they're named after and a 16,384-token context window. `judge-gemma3-27b:ctx16k` is the evaluation grader. LM Studio's server runs on port 1235 on this Mac; Ollama's runs on 11434.

## Partial installs in other environments

| Environment | CV-related packages | Notes |
| --- | --- | --- |
| sop-assistant `.venv` | torch 2.15.0, torchvision 0.29.2, transformers 5.24.1, ONNX Runtime 1.32.0, Docling 2.152.0 | Docling's dependencies; used only by Citewise |
| Langflow (uv tool) | transformers, ONNX Runtime, docling_core | Usable only inside Langflow |

## Not installed

No ready-made Apple Silicon builds were available for these on Dec 17, 2026:

- **sam2** (Segment Anything 2): installs from its GitHub repo on top of PyTorch
- **dlib** and **face-recognition**: `brew install dlib` provides dlib
- **decord**: use PyAV or OpenCV to read video frames instead
