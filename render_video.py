import argparse
import os
import sys
import time
import pygame
import math
import threading
import queue
import subprocess

# Must be set before pygame init to run headless if possible, though Windows might still require a window.
os.environ["SDL_VIDEODRIVER"] = "dummy"

try:
    import cv2
    import numpy as np
except ImportError:
    print("Error: opencv-python is not installed. Please install it using 'pip install opencv-python' or 'pip install -r requirements.txt'")
    sys.exit(1)

from src.map_viewer import MapViewer

def main():
    parser = argparse.ArgumentParser(description="Render HLL Geofences Replay to MP4 Video")
    parser.add_argument("--input", "-i", type=str, required=True, help="Path to the .jsonl replay file")
    parser.add_argument("--output", "-o", type=str, required=True, help="Path to the output .mp4 file")
    parser.add_argument("--fps", "-f", type=int, default=30, help="Frames per second for the output video (default: 30)")
    parser.add_argument("--speed", "-s", type=float, default=1.0, help="Simulation speed multiplier (default: 1.0 = real time)")
    parser.add_argument("--resolution", "-r", type=str, default="1920x1080", help="Video resolution (default: 1920x1080)")
    parser.add_argument("--hide-ui", action="store_true", help="Hide the user interface (scoreboard, chat, etc)")
    parser.add_argument("--encoder", type=str, choices=["opencv", "ffmpeg-cpu", "ffmpeg-nvenc"], default="opencv", help="Video encoding backend (default: opencv)")
    parser.add_argument("--cq", type=int, default=23, help="Constant quality for ffmpeg encoders (lower = better, default: 23)")
    parser.add_argument("--start-frame", type=int, default=0, help="First output video frame to render (for parallel chunk rendering)")
    parser.add_argument("--end-frame", type=int, default=None, help="Output video frame to stop before (exclusive, default: end of replay)")
    parser.add_argument("--preroll", type=float, default=30.0, help="Seconds of replay simulated (drawn, not encoded) before --start-frame so feeds/effects are warm (default: 30)")
    
    args = parser.parse_args()

    if not os.path.exists(args.input):
        print(f"Error: Input file '{args.input}' does not exist.")
        sys.exit(1)

    try:
        res_w, res_h = map(int, args.resolution.split("x"))
    except ValueError:
        print("Error: Invalid resolution format. Use WxH (e.g., 1920x1080)")
        sys.exit(1)

    print(f"Initializing MapViewer for rendering...")
    
    # Initialize Pygame in hidden/dummy mode
    pygame.init()
    pygame.display.set_mode((res_w, res_h))
    
    viewer = MapViewer(rcon_client=None)
    viewer.screen_size = (res_w, res_h)
    viewer.screen = pygame.display.set_mode((res_w, res_h))
    
    # Configure viewer
    viewer.app_state = "REPLAY"
    viewer.show_interface = not args.hide_ui
    
    print(f"Loading replay: {args.input}")
    # Extract filename from path to use in loader (loader expects filename relative to recordings_dir, 
    # but we can hack it by changing the dir)
    input_dir = os.path.dirname(os.path.abspath(args.input))
    input_file = os.path.basename(args.input)
    viewer.replayer.recording_dir = input_dir
    
    if not viewer.replayer.load_recording(input_file):
        print("Error: Failed to load recording.")
        sys.exit(1)

    # Force initialization of the replay state
    viewer.replayer.play()
    viewer.replayer.playback_speed = args.speed
    
    if not viewer.replayer.frames:
        print("Error: Replay file is empty.")
        sys.exit(1)
        
    total_duration = viewer.replayer.frames[-1].get("relative_time", 0.0)
    total_frames = int(math.ceil((total_duration / args.speed) * args.fps))
    start_frame = max(0, args.start_frame)
    end_frame = total_frames if args.end_frame is None else min(args.end_frame, total_frames)
    preroll_frames = int(round(args.preroll * args.fps / args.speed)) if start_frame > 0 else 0
    first_frame = max(0, start_frame - preroll_frames)

    print(f"Replay duration: {total_duration:.2f} seconds")
    print(f"Simulation speed: {args.speed}x")
    print(f"Target Video: {args.fps} FPS, {res_w}x{res_h}")
    print(f"Estimated Frames: {total_frames} (rendering {start_frame}..{end_frame}, preroll from {first_frame})")
    print(f"Output File: {args.output}")

    # Setup Video Encoder
    encoder = args.encoder
    proc = None
    out = None
    writer_thread = None
    frame_queue = None

    if encoder.startswith("ffmpeg"):
        vcodec = "h264_nvenc" if "nvenc" in encoder else "libx264"
        if vcodec == "h264_nvenc":
            quality = ['-preset', 'p4', '-rc', 'vbr', '-cq', str(args.cq), '-b:v', '0']
        else:
            quality = ['-preset', 'fast', '-crf', str(args.cq)]
        ffmpeg_cmd = [
            'ffmpeg', '-y', '-hide_banner', '-loglevel', 'error',
            '-f', 'rawvideo', '-vcodec', 'rawvideo',
            '-s', f'{res_w}x{res_h}', '-pix_fmt', 'rgb24',
            '-r', str(args.fps),
            '-i', '-',
            '-c:v', vcodec,
            *quality,
            '-pix_fmt', 'yuv420p',
            args.output
        ]
        try:
            proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE)
            print(f"Started FFmpeg with {vcodec} codec")
        except FileNotFoundError:
            print("Error: FFmpeg is not installed or not in PATH.")
            sys.exit(1)
    else:
        # Setup OpenCV VideoWriter with Threading
        fourcc = cv2.VideoWriter_fourcc(*'mp4v')
        out = cv2.VideoWriter(args.output, fourcc, args.fps, (res_w, res_h))
        if not out.isOpened():
            print("Error: Failed to open OpenCV VideoWriter. Check codec or output path.")
            sys.exit(1)
            
        frame_queue = queue.Queue(maxsize=300)
        
        def video_writer_worker():
            while True:
                frame_data = frame_queue.get()
                if frame_data is None:
                    break
                # Convert colors in the background thread to save main thread CPU
                frame_bgr = cv2.cvtColor(frame_data, cv2.COLOR_RGB2BGR)
                out.write(frame_bgr)
                frame_queue.task_done()
                
        writer_thread = threading.Thread(target=video_writer_worker, daemon=True)
        writer_thread.start()
        print("Started OpenCV writer in background thread")

    # Rendering loop
    dt = 1.0 / args.fps
    sim_dt = dt * args.speed
    current_sim_time = 0.0
    
    start_render_time = time.time()
    
    try:
        for i in range(first_frame, end_frame):
            # Advance simulation manually
            current_sim_time = i * sim_dt
            
            # Clamp to max
            if current_sim_time > total_duration:
                current_sim_time = total_duration
                
            # Hack the replayer to return exactly this time
            viewer.replayer.current_sim_time = current_sim_time
            viewer.replayer.playback_start_time = time.time() - (current_sim_time / args.speed)
            viewer.current_data_timestamp = current_sim_time
            
            # Force advance frame index based on sim time
            viewer.replayer.update()
            
            # Sync interpolation targets
            viewer._sync_replay_state()
            
            # Draw frame
            viewer.screen.fill((20, 20, 20))
            viewer._draw_map_and_ui(mouse_pos=(0, 0), now=current_sim_time)
            
            # Extract image from pygame screen directly as bytes (Fast)
            if i < start_frame:
                continue  # preroll: state warm-up only, not encoded

            raw_bytes = pygame.image.tobytes(viewer.screen, 'RGB')

            if encoder.startswith("ffmpeg"):
                # Write raw bytes directly to ffmpeg process
                proc.stdin.write(raw_bytes)
            else:
                # Convert to numpy array and send to queue (reshape without transpose)
                frame_rgb = np.frombuffer(raw_bytes, dtype=np.uint8).reshape((res_h, res_w, 3))
                frame_queue.put(frame_rgb)
            
            # Progress bar
            if i % 30 == 0 or i == end_frame - 1:
                done = i + 1 - start_frame
                todo = end_frame - start_frame
                progress = done / todo * 100
                elapsed = time.time() - start_render_time
                fps_render = (i + 1 - first_frame) / elapsed
                sys.stdout.write(f"\rRendering... {progress:.1f}% [{done}/{todo} frames] ({fps_render:.1f} fps)")
                sys.stdout.flush()
                
    except KeyboardInterrupt:
        print("\nRendering interrupted by user.")
    except Exception as e:
        print(f"\nError during rendering: {e}")
        import traceback
        traceback.print_exc()
    finally:
        print("\nFinalizing video file...")
        if encoder.startswith("ffmpeg") and proc:
            proc.stdin.close()
            proc.wait()
        elif encoder == "opencv" and frame_queue:
            frame_queue.put(None)
            writer_thread.join()
            if out is not None:
                out.release()
            
        pygame.quit()
        print(f"Done! Video saved to {args.output}")

if __name__ == "__main__":
    main()
