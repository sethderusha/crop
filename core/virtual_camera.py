import numpy as np

class VirtualCamera:
    def __init__(self, output_width, output_height, lerp_speed=0.08):
        self.out_w = output_width
        self.out_h = output_height
        
        # Camera speed
        self.lerp_speed = lerp_speed
        
        # Actual camera position
        self.cam_x = None
        self.cam_y = None
        
        # The "Shock Absorber" position
        self.smooth_target_x = None
        self.smooth_target_y = None
        
    def update(self, dancer_bbox, frame_width, frame_height):
        x1, y1, x2, y2 = dancer_bbox
        
        # Calculate the absolute center of the bounding box
        raw_cx = (x1 + x2) / 2
        # Offset slightly up to prioritize the head/chest over the feet
        raw_cy = (y1 + y2) / 2 - (self.out_h * 0.1)

        # Initialize positions on the very first frame
        if self.cam_x is None:
            self.cam_x = raw_cx
            self.cam_y = raw_cy
            self.smooth_target_x = raw_cx
            self.smooth_target_y = raw_cy

        # 1. SHOCK ABSORBER: Smooth out the raw bounding box jitter
        # This prevents the camera from jerking if the dancer throws an arm out
        self.smooth_target_x += (raw_cx - self.smooth_target_x) * 0.3
        self.smooth_target_y += (raw_cy - self.smooth_target_y) * 0.3

        # 2. RUBBER BAND: Smoothly pull the camera toward the shock absorber
        self.cam_x += (self.smooth_target_x - self.cam_x) * self.lerp_speed
        self.cam_y += (self.smooth_target_y - self.cam_y) * self.lerp_speed

        # 3. CALCULATE CROP BOUNDARIES
        crop_x1 = int(self.cam_x - (self.out_w / 2))
        crop_y1 = int(self.cam_y - (self.out_h / 2))
        crop_x2 = crop_x1 + self.out_w
        crop_y2 = crop_y1 + self.out_h

        # 4. STRICT VIDEO CLAMPING (Never render black bars)
        crop_x1 = max(0, min(crop_x1, frame_width - self.out_w))
        crop_y1 = max(0, min(crop_y1, frame_height - self.out_h))
        crop_x2 = crop_x1 + self.out_w
        crop_y2 = crop_y1 + self.out_h

        return [crop_x1, crop_y1, crop_x2, crop_y2]
