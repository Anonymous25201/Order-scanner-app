# AI Order Pad Scanner - Master Converter (USB Phone Scanner Ready)

Standalone web application for scanning handwritten footwear dealer order sheets, extracting order line-items using Gemini Vision AI, and downloading clean, formatted Excel (`.xlsx`) files directly tagged with the Dealer / Party Name.

## 🚀 Key Features

1. **Smartphone as USB Desk Scanner**:
   - Connect your phone via USB cable to your PC.
   - Use the built-in **"Live USB Scanner"** mode.
   - Position phone over the order pad and tap **Spacebar** to capture page by page directly into your Excel queue!
2. **Handwriting OCR Engine**:
   - Custom Gemini AI prompt tuned for handwritten footwear pads.
   - Handles color shorthand (`BK`, `BRN`, `MHD`, `N.BL`), two-tone colors (`BK/RD`), size ranges (`6x9`, `6x10`), and quantity additions (`2+5+5=12` split into distinct rows).
   - Handles ditto marks (`"`, `,,`, `-do-`), cross-outs, and verified checkmarks.
3. **Master Article List Cross-Referencing**:
   - Upload your article master CSV/Excel to auto-correct OCR typos against real inventory.
4. **Instant Excel Export**:
   - Generates `.xlsx` files named `[DEALER_NAME]_Extracted_Orders_[DATE].xlsx`.
   - Formatted header with Dealer Name, Page No, Month, Station, Article, Color, Size, Qty, and Grand Total.

---

## 📱 How to Use Smartphone as a USB Scanning Machine

### Step 1: Connect Smartphone to PC via USB
- **On Android 14+**:
  1. Plug phone into PC with USB cable.
  2. Pull down notification bar -> tap **"Charging this device via USB"**.
  3. Select **"Webcam"**. Windows recognizes your phone as a high-definition webcam immediately with no drivers!
- **On other Android or iPhone**:
  1. Install **DroidCam** or **Iriun Webcam** on both your phone and PC (free).
  2. Connect via USB cable.

### Step 2: Set up phone over your desk
- Mount the phone on a small desk tripod, phone stand, or gooseneck clamp pointing down at your paper order sheets.

### Step 3: Scan directly into Excel
1. Open `index.html` in Chrome or Edge on your PC.
2. Enter your Gemini API Key in the top bar.
3. Type the Dealer / Party Name (e.g. `VENUS ENTERPRISES` or `MAHALAXMI FOOTWEAR`).
4. Click **"Open Live USB Scanner"**.
5. Select your phone camera from the dropdown.
6. Slide the paper order pad under the phone.
7. Press **Spacebar** to capture!
8. Click **"Start AI Batch Extraction"**.
9. Click **"Export Excel (.xlsx)"** — your Excel spreadsheet is ready!
