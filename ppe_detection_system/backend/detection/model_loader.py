"""YOLO / Ultralytics compatibility patches (PyTorch 2.6+, legacy module paths)."""
import sys
import torch
from types import ModuleType  # used to dynamically create fake Python modules

# Allow loading checkpoints that reference old 'ultralytics.yolo' module path
# (e.g. Construction-PPE-Detection ppe.pt). Map to current ultralytics.nn.
def _register_ultralytics_yolo_compat():
    if "ultralytics.yolo" in sys.modules:
        return
    try:
        from ultralytics import nn
        import ultralytics.utils as ul_utils
        yolo = ModuleType("ultralytics.yolo")
        yolo.__path__ = []  # so Python treats it as a package (e.g. for ultralytics.yolo.utils)
        yolo.v8 = ModuleType("ultralytics.yolo.v8")
        yolo.v8.detect = ModuleType("ultralytics.yolo.v8.detect")
        yolo.v8.detect.DetectionModel = nn.tasks.DetectionModel
        yolo.v8.modules = ModuleType("ultralytics.yolo.v8.modules")
        yolo.v8.modules.block = nn.modules.block
        yolo.v8.modules.conv = nn.modules.conv
        yolo.v8.modules.head = nn.modules.head
        for name in dir(nn.modules):
            if not name.startswith("_"):
                setattr(yolo.v8.modules, name, getattr(nn.modules, name))
        yolo.utils = ul_utils
        sys.modules["ultralytics.yolo"] = yolo
        sys.modules["ultralytics.yolo.v8"] = yolo.v8
        sys.modules["ultralytics.yolo.v8.detect"] = yolo.v8.detect
        sys.modules["ultralytics.yolo.v8.modules"] = yolo.v8.modules
        sys.modules["ultralytics.yolo.v8.modules.block"] = nn.modules.block
        sys.modules["ultralytics.yolo.v8.modules.conv"] = nn.modules.conv
        sys.modules["ultralytics.yolo.v8.modules.head"] = nn.modules.head
        sys.modules["ultralytics.yolo.utils"] = ul_utils
    except Exception:
        pass

_register_ultralytics_yolo_compat()

# Fix for PyTorch 2.6+ weights_only security feature
# Patch ultralytics torch_safe_load to use weights_only=False for trusted model files
def patch_ultralytics_loader():
    """Patch ultralytics to work with PyTorch 2.6+ security changes"""
    try:
        from ultralytics.nn import tasks
        
        # Store original function
        original_torch_safe_load = tasks.torch_safe_load
        
        # Create patched version
        def patched_torch_safe_load(file):
            """Patched version that uses weights_only=False for trusted YOLOv8 models"""
            # Use weights_only=False for trusted model files from GitHub
            # This is safe since we're loading from a known trusted source
            return torch.load(file, map_location='cpu', weights_only=False), file
        
        # Apply patch
        tasks.torch_safe_load = patched_torch_safe_load
    except (ImportError, AttributeError):
        # If patching fails, continue - newer ultralytics versions may handle this
        pass

# Apply patch before importing YOLO
patch_ultralytics_loader()

from ultralytics import YOLO
