from ultralytics import YOLO
import torch

class Tracker:
    def __init__(self, model_version='yolov8n.pt'):
        if torch.cuda.is_available():
            self.device = 'cuda'
        elif torch.backends.mps.is_available():
            self.device = 'mps'
        else:
            self.device = 'cpu'
        self.model = YOLO(model_version)
        self.model.to(self.device)

    def track_video(self, video_path):
        return self.model.track(
            source=video_path, 
            stream=True, 
            persist=True, 
            classes=[0], 
            tracker="botsort.yaml", # Changed from bytetrack for better ReID
            verbose=False
        )
