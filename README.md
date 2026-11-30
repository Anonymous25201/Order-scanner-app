# AI Order Pad Scanner - Master Converter (USB Phone Scanner & Vercel Cloud Ready)

Standalone web application for scanning handwritten footwear dealer order sheets, extracting order line-items using Gemini Vision AI, and downloading clean, formatted Excel (`.xlsx`) files directly tagged with the Dealer / Party Name.

---

## ☁️ How to Deploy & Host Permanently on Vercel

Hosting on Vercel allows you and your staff to access the scanner from any phone, tablet, or PC worldwide 24/7 without needing a local PC or tunnel running. The backend serverless function protects your **Gemini API Key** securely on the server.

### Option A: Deploy via GitHub (Recommended)
1. **Push to GitHub**:
   - Create a repository on your GitHub account (e.g. `indus-order-scanner`).
   - Run in this project folder:
     ```bash
     git remote add origin https://github.com/<your-username>/<repo-name>.git
     git branch -M main
     git push -u origin main
     ```
2. **Import into Vercel**:
   - Go to [vercel.com](https://vercel.com) and log in.
   - Click **"Add New..."** → **"Project"**.
   - Select your GitHub repository and click **"Import"**.
3. **Add Gemini API Key (Secure Backend Integration)**:
   - Before clicking Deploy, expand **"Environment Variables"**.
   - **Key**: `GEMINI_API_KEY`
   - **Value**: Your Google Gemini API Key
   - Click **"Add"**.
4. **Deploy**:
   - Click **"Deploy"**. Within ~30 seconds, Vercel gives you a live permanent production URL (e.g. `https://indus-order-scanner.vercel.app`).

### Option B: Deploy directly using Vercel CLI
If you prefer deploying directly from your terminal:
1. Open PowerShell / Command Prompt in this folder.
2. Run:
   ```bash
   npx vercel
   ```
3. Follow the one-time interactive login prompt in your browser.
4. Add your API key:
   ```bash
   npx vercel env add GEMINI_API_KEY
   ```
5. Deploy to production:
   ```bash
   npx vercel --prod
   ```

---

## 🚀 Key Features

1. **📱 Phone Camera Scan Mode (fastest — no PC transfer)**:
   - Open the page on your phone and tap **"Phone Camera Scan Mode"** — the rear camera opens full-screen.
   - Tap **"Capture & Auto-Read Page"** for each order pad page: Gemini AI reads it **immediately** and the rows appear in the table as you scan.
   - Review/correct the rows, then tap **"Export Excel (.xlsx)"**.
   - Rows **autosave** on the device, so closing the tab or restarting the browser never loses data.
2. **Smartphone as USB Desk Scanner**:
   - Connect your phone via USB cable to your PC.
   - Use the built-in **"Live USB Scanner"** mode.
   - Position phone over the order pad and tap **Spacebar** to capture page by page directly into your Excel queue!
3. **Handwriting OCR Engine**:
   - Custom Gemini AI prompt tuned for handwritten footwear pads.
   - Handles color shorthand (`BK`, `BRN`, `MHD`, `N.BL`), two-tone colors (`BK/RD`), size ranges (`6x9`, `6x10`), and quantity additions (`2+5+5=12` split into distinct rows).
   - Handles ditto marks (`"`, `,,`, `-do-`), cross-outs, and verified checkmarks.
4. **Master Article List Cross-Referencing**:
   - Upload your article master CSV/Excel to auto-correct OCR typos against real inventory.
5. **Instant Excel Export**:
   - Generates `.xlsx` files named `[DEALER_NAME]_Extracted_Orders_[DATE].xlsx`.
   - Formatted header with Dealer Name, Page No, Month, Station, Article, Color, Size, Qty, and Grand Total.

---

## 📱 Method 1: Scan Order Pads Directly on Your Phone (Recommended)

1. Open the deployed URL in Chrome/Safari on your phone.
2. Enter your **Gemini API Key** once (it is remembered) and type the **Dealer / Party Name**.
3. Tap **"Phone Camera Scan Mode / फोन कैमरा से सीधे स्कैन करें"**.
4. Lay the order pad flat, align it in the viewfinder, and tap **"Capture & Auto-Read Page"**.
   - Each capture is sent to Gemini instantly — rows land in the table while you keep scanning.
   - Use the **bulb button** for the flashlight in low light.
5. Repeat for every page. Fix anything in the table (search, find & replace, delete rows).
6. Tap **"Export Excel (.xlsx)"** — the file downloads to your phone. Share it to your PC via WhatsApp, Google Drive, Email or cable.

> Alternatives on the phone: **"Take Photo"** opens the camera directly, and **"Drag & Drop Photos Here"** / the gallery box lets you add 10–20 pages at once — they are auto-read one by one in sequence.

---

## 📱 Method 2: Use the Smartphone as a USB Scanning Machine (PC workflow)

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
4. Click **"Connect iVCam Scanner (Spacebar)"**.
5. Select your phone camera from the dropdown.
6. Slide the paper order pad under the phone.
7. Press **Spacebar** to capture! (captured pages auto-read into the table)
8. Or click **"Scan Pending Pages"** to read everything still in the queue.
9. Click **"Export Excel (.xlsx)"** — your Excel spreadsheet is ready!
