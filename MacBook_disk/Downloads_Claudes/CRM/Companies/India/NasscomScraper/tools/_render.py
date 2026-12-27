import fitz

doc = fitz.open('screencapture-nasscom-in-members-listing-2026-08-06-09_57_01.pdf')

# Render first page at higher DPI to inspect
page = doc[0]
pix = page.get_pixmap(matrix=fitz.Matrix(1.5, 1.5))
pix.save('_page0.png')
print('saved _page0.png', pix.width, pix.height)

# Also check last page
page = doc[-1]
pix = page.get_pixmap(matrix=fitz.Matrix(1.5, 1.5))
pix.save('_page89.png')
print('saved _page89.png', pix.width, pix.height)

# Middle page
page = doc[45]
pix = page.get_pixmap(matrix=fitz.Matrix(1.5, 1.5))
pix.save('_page45.png')
print('saved _page45.png', pix.width, pix.height)

# Check image xrefs uniqueness across pages
xrefs0 = set(img[0] for img in doc[0].get_images())
xrefs1 = set(img[0] for img in doc[1].get_images())
print('page0 xrefs sample:', list(xrefs0)[:10])
print('same images page0 and page1?', xrefs0 == xrefs1)
print('num unique xrefs page0:', len(xrefs0))
