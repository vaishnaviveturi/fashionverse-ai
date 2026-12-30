# ComfyUI Local Free Image Generation Setup (Windows 11 · AMD GPU · 16 GB RAM)

> **Important honesty note:** Local ComfyUI generation has **zero API quota/cost**, but your Windows PC **must remain switched on** and accessible to FastAPI while generating. If your PC is off or ComfyUI is stopped, FashionVerse AI automatically stays on **Pollinations** (primary online free provider).

## 1. Check Your Exact AMD GPU First

Open **PowerShell** and run:
```powershell
Get-CimInstance Win32_VideoController | Select-Object Name, AdapterRAM, DriverVersion
```

- **ROCm on Windows** officially supports only newer RDNA3/RDNA4/selected AMD GPUs (e.g., RX 7900/7800/7700/7600 series). Check AMD's ROCm Windows support matrix before installing ROCm.
- **For older AMD GPUs or integrated Radeon iGPUs**, use **DirectML** (`torch-directml`) or **CPU fallback** (`--cpu`). With **16 GB RAM**, stick to lightweight **SD 1.5** photorealistic checkpoints (`512×768`) rather than large SDXL/FLUX models.

## 2. Install ComfyUI (Portable or venv)

```powershell
# Option A: DirectML (broadest Windows 11 AMD compatibility)
git clone https://github.com/comfyanonymous/ComfyUI.git C:\ComfyUI
cd C:\ComfyUI
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install torch-directml
pip install -r requirements.txt

# Put a photorealistic SD1.5 checkpoint in:
# C:\ComfyUI\models\checkpoints\v1-5-pruned-emaonly.safetensors
```

## 3. Run ComfyUI Local API

```powershell
# AMD DirectML:
python main.py --directml --listen 127.0.0.1 --port 8188

# CPU fallback (slower, works on any PC):
python main.py --cpu --listen 127.0.0.1 --port 8188
```

## 4. Connect to FashionVerse AI Backend

In `C:\Users\vaish\OneDrive\Desktop\FASHIONVERSE-AI\backend\.env`:
```env
# Pollinations stays primary online provider; ComfyUI acts as free local fallback
IMAGE_GEN_PROVIDER=pollinations
IMAGE_GEN_FALLBACK_PROVIDER=auto
COMFYUI_ENABLED=true
COMFYUI_URL=http://127.0.0.1:8188
COMFYUI_CHECKPOINT=v1-5-pruned-emaonly.safetensors
```

To make ComfyUI the primary provider when running locally:
```env
IMAGE_GEN_PROVIDER=comfyui
```

Restart FastAPI (`python -m uvicorn app.main:app --reload --port 8000`) and verify:
`GET http://127.0.0.1:8000/api/v1/creator/image-status`
