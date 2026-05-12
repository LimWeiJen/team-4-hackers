import cv2
import numpy as np
import os
from collections import deque, Counter

def nothing(x):
    pass

def load_templates(template_folder="templates", size=(50, 50)):
    """Loads and preprocesses all letter templates from the target folder."""
    templates = {}
    if not os.path.exists(template_folder):
        print(f"Warning: Folder '{template_folder}' not found. Please create it and add your letter images.")
        return templates

    for filename in os.listdir(template_folder):
        if filename.endswith((".png", ".jpg", ".jpeg")):
            # Extract the letter from the filename (e.g., 'B.png' -> 'B')
            letter = filename.split('.')[0].upper() 
            img_path = os.path.join(template_folder, filename)
            
            template_img = cv2.imread(img_path, cv2.IMREAD_GRAYSCALE)
            if template_img is not None:
                template_img = cv2.flip(template_img, 1)
                # Binarize the template so it's strictly black and white
                _, thresh = cv2.threshold(template_img, 127, 255, cv2.THRESH_BINARY_INV)
                templates[letter] = cv2.resize(thresh, size)
    
    print(f"Loaded {len(templates)} templates: {list(templates.keys())}")
    return templates

def detect_and_match():
    # cap = cv2.VideoCapture("http://localhost:8080/video")
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("Error: Could not access webcam")
        return

    # 1. Load templates and define logic sets before the camera loop starts
    templates = load_templates()
    if templates:
        # Extract just the images from the dictionary
        template_images = list(templates.values())
        
        # Stitch all 50x50 images together horizontally
        template_display = cv2.hconcat(template_images)
        
        # Create a window to show the black and white templates
        cv2.imshow("Loaded Templates (Black & White)", template_display)

    real_cubes = ['B', 'C', 'E', 'M', 'R', 'U']
    fake_cubes = ['H', 'N', 'O', 'P']

    cv2.namedWindow("Trackbars")

    # Yellow HSV initial values
    cv2.createTrackbar("LH", "Trackbars", 134, 180, nothing)
    cv2.createTrackbar("UH", "Trackbars", 180, 180, nothing)
    cv2.createTrackbar("LS", "Trackbars", 100, 255, nothing)
    cv2.createTrackbar("US", "Trackbars", 255, 255, nothing)
    cv2.createTrackbar("LV", "Trackbars", 100, 255, nothing)
    cv2.createTrackbar("UV", "Trackbars", 255, 255, nothing)

    detection_buffer = deque(maxlen=15)

    while True:
        ret, frame = cap.read()
        if not ret: 
            break

        frame = cv2.flip(frame, 1)
        frame = cv2.resize(frame, (640, 480))
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)

        cube_detected = False

        l_h = cv2.getTrackbarPos("LH", "Trackbars")
        u_h = cv2.getTrackbarPos("UH", "Trackbars")
        l_s = cv2.getTrackbarPos("LS", "Trackbars")
        u_s = cv2.getTrackbarPos("US", "Trackbars")
        l_v = cv2.getTrackbarPos("LV", "Trackbars")
        u_v = cv2.getTrackbarPos("UV", "Trackbars")

        lower = np.array([l_h, l_s, l_v])
        upper = np.array([u_h, u_s, u_v])
        mask = cv2.inRange(hsv, lower, upper)

        kernel = np.ones((5, 5), np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)

        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area < 1000:
                continue

            epsilon = 0.02 * cv2.arcLength(cnt, True)
            approx = cv2.approxPolyDP(cnt, epsilon, True)

            if len(approx) == 4:
                cv2.drawContours(frame, [approx], 0, (0, 255, 255), 3)
                
                # Extract 4 points of the yellow square for perspective warp 
                # This un-tilts the face of the cube back to a perfect square!
                pts = approx.reshape(4, 2)
                pts = pts[np.argsort(pts[:, 1])]  # Sort by Y-coordinate
                
                top_pts = pts[:2]
                bottom_pts = pts[2:]
                
                # Sort top and bottom points by X-coordinate
                tl, tr = top_pts[np.argsort(top_pts[:, 0])]
                bl, br = bottom_pts[np.argsort(bottom_pts[:, 0])]
                
                rect = np.array([tl, tr, br, bl], dtype="float32")
                
                # Compute width and height of the new flat image
                widthA = np.sqrt(((br[0] - bl[0]) ** 2) + ((br[1] - bl[1]) ** 2))
                widthB = np.sqrt(((tr[0] - tl[0]) ** 2) + ((tr[1] - tl[1]) ** 2))
                maxWidth = max(int(widthA), int(widthB))

                heightA = np.sqrt(((tr[0] - br[0]) ** 2) + ((tr[1] - br[1]) ** 2))
                heightB = np.sqrt(((tl[0] - bl[0]) ** 2) + ((tl[1] - bl[1]) ** 2))
                maxHeight = max(int(heightA), int(heightB))

                # Since it's a cube face, we enforce a perfect square
                side = max(maxWidth, maxHeight)

                # Only process if the box is decently sized and templates are loaded
                if side > 20 and templates:
                    # Define destination points for the perfectly flat square
                    dst = np.array([
                        [0, 0],
                        [side - 1, 0],
                        [side - 1, side - 1],
                        [0, side - 1]], dtype="float32")
                    
                    # Warp the perspective to get a completely flat, non-tilted view of the cube!
                    M_warp = cv2.getPerspectiveTransform(rect, dst)
                    roi = cv2.warpPerspective(frame, M_warp, (side, side))
                    
                    # Need x and y for cv2.putText later
                    x, y = int(tl[0]), int(tl[1])
                    
                    # --- 2. TEMPLATE MATCHING PIPELINE ---
                    gray_roi = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
                    
                    # Use Otsu's to automatically find the best threshold for current lighting
                    _, binarized_roi = cv2.threshold(gray_roi, 127, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
                    
                    # Morphology to combat glossy surface glare
                    glare_kernel = np.ones((3,3), np.uint8)
                    binarized_roi = cv2.morphologyEx(binarized_roi, cv2.MORPH_CLOSE, glare_kernel)

                    # Look for the letter itself inside the binarized yellow square
                    roi_contours, _ = cv2.findContours(binarized_roi, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                    
                    if roi_contours:
                        # Assume the largest dark shape inside the square is the letter
                        c_letter = max(roi_contours, key=cv2.contourArea)
                        lx, ly, lw, lh = cv2.boundingRect(c_letter)
                        
                        # Check that the letter isn't just a tiny speck of noise
                        if lw > 10 and lh > 10:
                            # Crop tightly around the letter and resize to 50x50
                            tight_roi = binarized_roi[ly:ly+lh, lx:lx+lw]
                            processed_roi = cv2.resize(tight_roi, (50, 50))

                            best_score = -1
                            best_letter = None

                            # Compare the camera's letter against all loaded templates
                            for letter, template in templates.items():
                                res = cv2.matchTemplate(processed_roi, template, cv2.TM_CCOEFF_NORMED)
                                score = np.max(res)
                                if score > best_score:
                                    best_score = score
                                    best_letter = letter

                            # --- Temporal Voting (Sampling) ---
                            
                            # Only add to the buffer if the OpenCV math isn't pure noise.
                            # We set a low bar (e.g., > 0.2) just to filter out random background static
                            if best_letter is not None and best_score > 0.01:
                                detection_buffer.append(best_letter)
                                cube_detected = True

                            # Only display a result if we have collected some samples
                            if len(detection_buffer) > 0:
                                # Count the occurrences of each letter in our 15-frame buffer
                                counts = Counter(detection_buffer)
                                
                                # Get the most common letter and how many times it appeared
                                stable_letter, count = counts.most_common(1)[0]
                                
                                # Calculate how "stable" this reading is as a percentage
                                stability = (count / len(detection_buffer)) * 100

                                status = ""
                                color = (255, 255, 255) 
                                
                                # Check the STABLE letter against your sets, not the 1-frame letter
                                if stable_letter in real_cubes:
                                    status = "- REAL"
                                    color = (0, 255, 0)
                                elif stable_letter in fake_cubes:
                                    status = "- FAKE"
                                    color = (0, 0, 255)
                                
                                # Format: "Result: B (100% stable) - REAL"
                                display_text = f"Result: {stable_letter} ({stability:.0f}% stable) {status}"

                                print(display_text)
                                
                                cv2.putText(frame, display_text, (x, y - 15), 
                                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)

                # Compute and draw centroid
                M = cv2.moments(cnt)
                if M["m00"] != 0:
                    cx = int(M["m10"] / M["m00"])
                    cy = int(M["m01"] / M["m00"])
                    cv2.circle(frame, (cx, cy), 6, (0, 0, 255), -1)

        if not cube_detected:
            detection_buffer.clear()

        cv2.imshow("Frame", frame)
        cv2.imshow("Mask", mask)

        key = cv2.waitKey(1) & 0xFF

        if key == ord('q'):
            break

    cap.release()
    cv2.destroyAllWindows()

if __name__ == "__main__":
    detect_and_match()