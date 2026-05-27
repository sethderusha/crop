import ffmpeg


class RendererError(RuntimeError):
    pass

class Renderer:
    def __init__(self, original_video_path, output_path, fps, crop_w, crop_h, final_w=1080, final_h=1920):
        video_input = ffmpeg.input(
            'pipe:', 
            format='rawvideo', 
            pix_fmt='bgr24', 
            s=f'{crop_w}x{crop_h}', 
            r=fps
        )
        
        # QUALITY UPGRADE: Using safer kwargs for the unsharp filter so FFmpeg doesn't panic
        scaled_video = (
            video_input
            .filter('scale', final_w, final_h, flags='lanczos')
            .filter('unsharp', luma_msize_x=5, luma_msize_y=5, luma_amount=1.0) 
        )
        
        output_kwargs = {
            'vcodec': 'libx264',
            'pix_fmt': 'yuv420p',
            'preset': 'medium',
            'crf': 18,
            'strict': 'experimental'
        }

        probe = ffmpeg.probe(original_video_path)
        has_audio = any(stream['codec_type'] == 'audio' for stream in probe['streams'])

        if has_audio:
            audio_input = ffmpeg.input(original_video_path).audio
            stream = ffmpeg.output(scaled_video, audio_input, output_path, acodec='aac', audio_bitrate='192k', **output_kwargs)
        else:
            print("Notice: No audio stream detected in source video.")
            stream = ffmpeg.output(scaled_video, output_path, **output_kwargs)
        
        # We removed quiet=True. If it crashes now, it will scream the exact reason into your terminal.
        self.process = (
            stream
            .overwrite_output()
            .run_async(pipe_stdin=True) 
        )
    
    def write_frame(self, frame):
        try:
            self.process.stdin.write(frame.tobytes())
        except BrokenPipeError:
            raise RendererError("FFmpeg pipe broke unexpectedly during frame write.")
        
    def close(self):
        if self.process.stdin and not self.process.stdin.closed:
            self.process.stdin.close()
        self.process.wait()
