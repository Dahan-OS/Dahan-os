# Adding Real Home Timelines to Squarespace

You need a Squarespace plan that runs JavaScript in Code Blocks (Core/Business or higher; the Personal plan does not).

## 1. Upload the 24 photos (one time, about 10 minutes)
Squarespace serves uploaded files at `yoursite.com/s/<file name>`, which is where the code looks for them.
1. Open any page in the editor (a hidden scratch page is fine) and add a Text block.
2. Type a word, highlight it, click the link icon, choose **File**, then **Upload file**.
3. Select the photos from the `photos` folder. Upload them all, keeping the file names exactly as they are.
4. Check one: open `https://primefivehomes.com/s/824-sycamore--new-street.jpg` in your browser. If the photo shows, you're set.
   You can delete the scratch text afterwards; the uploaded files stay.

## 2. Add the section to a page
1. Edit the page (for example "Projects") and add a **Code** block. Set it to **HTML** and turn **Display Source** off.
2. Open `timelines-code-block.html`, copy everything, and paste it into the Code block.
3. Save and view the live page. Squarespace doesn't run scripts while you're editing, so the slider only works on the live or preview page.

## Settings
- The "Book a consultation" button links to `/contact`. To change it, search the code for `href="/contact"`.
- To hide the big Sycamore slider at the top (for example, until the photo rights are confirmed), delete the block that starts with `<header class="pft-hero">` and ends with `</header>`.
- If your photos end up at a different address, change `data-img="/s/"` near the top of the markup to that folder, keeping the trailing slash.
