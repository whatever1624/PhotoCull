# /// script
# requires-python = ">=3.15"
# dependencies = [
#     "configparser>=7.3.0",
#     "exif>=1.6.1",
#     "hidapi==0.16.0",
#     "pillow>=12.3.0",
#     "pillow-heif==1.9.0",
#     "plum-dispatch>=2.10.1",
# ]
# ///
"""
Main PhotoCull script
Dependencies declared above (copied from pyproject.toml)
"""
# Python standard libraries
import os
import hid
import time
import tkinter

# Project python modules
import utils
import decodeDS4
from parseSettings import parseSettings
from photoClass import getDateTimeFast, rotatePhoto, Photo

# -------------------------------------------------------------------------------------------------------------------- #

# Load settings
settingsFileName = "settings.ini"
settings = parseSettings(settingsFileName)

# -------------------------------------------------------------------------------------------------------------------- #

# List HID devices as vendor_id:product_id | product_string
print("HID devices:")
hidDevices = {f"0x{d['vendor_id']:04x}:0x{d['product_id']:04x}": d['product_string'] for d in hid.enumerate()}
hidDevices = dict(sorted(hidDevices.items()))
print("\n".join([f"\t{key} | {val}" for key, val in hidDevices.items()]))

# Connect to DualShock 4 controller
print(f"\nConnecting to DualShock 4 controller at {settings['ds4VendorID']:04x}:{settings['ds4ProductID']:04x}")
lenReport = 8 * 64
ds4 = hid.device()
try:
    ds4.open(settings['ds4VendorID'], settings['ds4ProductID'])
    ds4.set_nonblocking(True)
    print("Connected :)")
except OSError:
    print("Failed to connect :(")

# HID report setup
tTimeoutms = 0.5 * 1e-3 / settings['fpsLimit']
nullReport = [0] * lenReport

# -------------------------------------------------------------------------------------------------------------------- #

# Create the cull and favs subfolders, and store the photos folder setting as its own variable
photosFolder = settings['photosFolder']
cullFolder = os.path.join(photosFolder, settings['cullFolderName'])
favsFolder = os.path.join(photosFolder, settings['favsFolderName'])
print()
for folder in (cullFolder, favsFolder):
    print(f"Creating subfolder {os.path.split(folder)[-1]}")
    try:
        os.mkdir(folder)
    except FileExistsError:
        print(f"Folder already exists")

# -------------------------------------------------------------------------------------------------------------------- #

# Get all photos matching the valid file extensions, in ascending EXIF datetime order
print(f"\nFinding photos with extensions {settings['photoFileExts']} in photos folder {settings['photosFolder']}")
entries = [*os.scandir(folder) for folder in (photosFolder, cullFolder, favsFolder)]
photoPaths = [entry.path for entry in entries
              if entry.is_file() and any([entry.name.lower().endswith(ext) for ext in settings['photoFileExts']])]
photoPaths.sort(key=lambda path: getDateTimeFast(path))
NPhotos = len(photoPaths)
print(f"Found {NPhotos} photo(s) " +
      f"({len([path for path in photoPaths if path.startswith(cullFolder)])} in cull folder, " +
      f"{len([path for path in photoPaths if path.startswith(favsFolder)])} in favourites folder)")
if NPhotos == 0:
    exit()

# Find auxiliary files with the same name (minus extension) as each photo file, with support for iPhone portrait mode
# So that if the photo is moved, the auxiliary files (e.g. raw file, live photo video component) are moved also
print(f"Finding files with the same names as photo names for auxiliary file handling")
auxFilePaths = []
for photoPath in photoPaths:
    nameMinusExt = utils.getFileNameMinusExt(photoPath)
    auxFilePaths.append([entry.path for entry in entries if
                            entry.path != photoPath
                            and (utils.getFileNameMinusExt(entry.name) == nameMinusExt
                                 or utils.getFileNameMinusExt(entry.name.replace('IMG_O', 'IMG_')) == nameMinusExt)])
print(f"Found {len([*paths for paths in auxFilePaths])} auxiliary file(s)")

# -------------------------------------------------------------------------------------------------------------------- #

# Toggle control variables
BKeepZoomPan = settings['BKeepZoomPan']
BAutoAdvance = settings['BAutoAdvance']
BQuit = False

# Button pressed variables (to avoid continually toggling states while held pressed)
BPressedJumpZoom = False
BPressedRotate = False
BPressedKeepZoomPan = False
BPressedCull = False
BPressedFav = False
BPressedAutoAdvance = False

# Control variables
BReloadPhoto = True
rZoom = 1
xFocus = -1
yFocus = -1
rZoomTarget = 0
xFocusTarget = 0
yFocusTarget = 0

# Initialisation to make the syntax checker happy
photo = Photo(None, None)

# -------------------------------------------------------------------------------------------------------------------- #

# Find the index of the start photo
print(f"\nFinding index of the start photo {settings['startPhotoName']}")
try:
    index = [utils.getFileNameMinusExt(photoPath).lower()
             for photoPath in photoPaths].index(settings['startPhotoName'].lower())
except ValueError:
    index = utils.getNextIndex(-1, True, BAutoAdvance, photoPaths, cullFolder)
    print(f"Start photo not found, starting from index 0 as fallback")

# -------------------------------------------------------------------------------------------------------------------- #

# Set up the GUI window
print("\nStarting GUI")
window = tkinter.Tk()
window.title("PhotoCull")
window.geometry(f"{settings['wWindow']}x{settings['hWindow']}+0+0")
window.configure(background=settings['backgroundColour'])
window.update()

# GUI panels
photoPanel = tkinter.Canvas(window, bg=settings['backgroundColour'], highlightthickness=0)
textPanel = tkinter.Label(window, text="", justify='left', anchor='n', font=('PT Mono', settings['infoFontSize']),
                          fg=settings['textColour'], bg=settings['backgroundColour'])
sortPanel = tkinter.Label(window, text="", fg=settings['textColour'], bg=settings['backgroundColour'])

# GUI panel object IDs
photoPanelImageID = photoPanel.create_image(0, 0)

# GUI variables
prevWindowGeometry = [0, 0, 0, 0]
wTextPanel = 0
hTextPanel = 0
wSortPanel = 0
hSortPanel = 0
rLOD = False

# GUI flags
BUpdateText = True
BUpdateImage = True
BUpdateSort = True

# Controls text
controlsTextList = [
    ["Next photo:", "▶"],
    ["Previous photo:", "◀"],
    ["Jump-zoom in:", "▲"],
    ["Jump-zoom out:", "▼"],
    ["Zoom in:", "R2"],
    ["Zoom out:", "L2"],
    ["Pan:", "Left joystick"],
    ["Rotate ↻:", "R1"],
    ["Rotate ↺:",  "L1"],
    ["Toggle cull:", "x"],
    ["Toggle favourite:", "○"],
    [utils.convertCaps("Toggle keep zoom/pan:", BKeepZoomPan), "□"],
    [utils.convertCaps("Toggle auto-advance:", BAutoAdvance), "△"],
    ["", ""],
    ["Quit:", "T-pad click"],
]
indexCull = 9
indexFav = 10
indexKeepZoomPan = 11
indexAutoAdvance = 12

# -------------------------------------------------------------------------------------------------------------------- #

# Timing variables
dtTarget = 1 / float(settings['fpsLimit'])
dt = dtTarget
tNext = time.time() + dtTarget

# GUI loop
try:
    while not BQuit:
        # Update window title with framerate
        window.title(f"PhotoCull (FPS: {1 / dt:.1f})")

        # Get window geometry
        windowGeometry = [int(geo) for geo in window.geometry().replace('x', '+').split('+')]
        wWindow, hWindow, _, _ = windowGeometry
        wPhotoPanel = wWindow - wTextPanel
        hPhotoPanel = hWindow
        # If window size changed
        if windowGeometry[:2] != prevWindowGeometry[:2]:
            # Update GUI flags
            BUpdateImage = True
            BUpdateText = True
            BUpdateSort = True
        prevWindowGeometry = windowGeometry

        # ------------------------------------------------------------------------------------------------------------ #

        # Priority inputs
        # Read controller report and pad to full length
        try:
            ds4Report = ds4.read(lenReport, tTimeoutms)
            ds4Report = ds4Report + [0] * (lenReport - len(ds4Report))
        except ValueError:
            ds4Report = nullReport

        # Get shared D-pad controller inputs
        directionDPad = decodeDS4.get_directionDPad(ds4Report)

        # Next/previous photo - D-pad right (E) / D-pad left (W)
        if directionDPad in ('E', 'W'):
            BForward = directionDPad == 'E'
            index = utils.getNextIndex(index, BForward, BAutoAdvance, photoPaths, cullFolder)
            # Update reload photo flag
            BReloadPhoto = True

        # Rotate CW/CCW - R1 / L1
        BRotateCW = bool(decodeDS4.get_buttonR1(ds4Report))
        BRotateCCW = bool(decodeDS4.get_buttonL1(ds4Report))
        if (BRotateCW or BRotateCCW) and not (BRotateCW and BRotateCCW):
            if not BPressedRotate:
                rotatePhoto(photoPaths[index], BRotateCW)
                # Update reload photo flag
                BReloadPhoto = True
                # Update GUI flags
                BUpdateImage = True
                BUpdateText = True
                # Rotate focus coordinates to match new rotation
                xFocusTarget = yFocusTarget if BRotateCW else photo.hOriginal - yFocusTarget
                yFocusTarget = xFocusTarget if BRotateCW else photo.wOriginal - xFocusTarget
            BPressedRotate = True
        else:
            BPressedRotate = False

        # ------------------------------------------------------------------------------------------------------------ #

        # Reload photo
        if BReloadPhoto:
            BReloadPhoto = False
            # Update GUI flags
            BUpdateImage = True
            BUpdateText = True
            BUpdateSort = True
            # Initialise photo
            photo = Photo(index, photoPaths)
            # Initialise current resize and focus values
            rZoom = 1
            xFocus = -1
            yFocus = -1
            # Update resize and focus targets
            if not BKeepZoomPan:
                rZoomTarget = 0
                xFocusTarget = photo.wOriginal / 2
                yFocusTarget = photo.hOriginal / 2
            # Update control text for sort status
            controlsTextList[indexCull][0] = utils.convertCaps(controlsTextList[indexCull][0],
                                                               utils.isCull(photoPaths[index], cullFolder))
            controlsTextList[indexFav][0] = utils.convertCaps(controlsTextList[indexFav][0],
                                                              utils.isFav(photoPaths[index], favsFolder))
        else:
            # Generate a new LOD for the photo each frame, until the LODs have all been generated
            rLODNew = photo.calcLODsLazy()
            # Update the photo if the LOD ratio is compatible with the zoom ratio, or once all LODs are generated
            if rLOD < rZoom <= rLODNew or (rLOD > 0 and rLODNew == 0):
                BUpdateImage = True
            rLOD = rLODNew

        # ------------------------------------------------------------------------------------------------------------ #

        # Non-priority inputs
        # Read controller report and pad to full length
        try:
            ds4Report = ds4.read(lenReport, tTimeoutms)
            ds4Report = ds4Report + [0] * (lenReport - len(ds4Report))
        except ValueError:
            ds4Report = nullReport

        # Get shared D-pad controller inputs
        directionDPad = decodeDS4.get_directionDPad(ds4Report)

        # Jump-zoom in/out - D-pad up (N) / D-pad down (S)
        if directionDPad in ('N', 'S'):
            if not BPressedJumpZoom:
                if directionDPad == 'N':
                    rZoomTarget = settings['rZoomJump'] if rZoom < settings['rZoomJump'] else settings['rZoomMax']
                else:
                    rZoomTarget = 0 if rZoom <= settings['rZoomJump'] else settings['rZoomJump']
            BPressedJumpZoom = True
        else:
            BPressedJumpZoom = False

        # Zoom (clamped to bounds) - R2 trigger (in) and L2 trigger (out)
        triggerR2 = utils.calcInputWithDeadzone(decodeDS4.get_triggerR2(ds4Report), settings['rDeadzone'])
        triggerL2 = utils.calcInputWithDeadzone(decodeDS4.get_triggerL2(ds4Report), settings['rDeadzone'])
        rZoomTarget = utils.clamp(rZoomTarget * (1 + dt * settings['vZoom'] * (triggerR2 - triggerL2)),
                                  min(wPhotoPanel / photo.wOriginal, hPhotoPanel / photo.hOriginal),
                                  settings['rZoomMax'])

        # Pan (clamped to bounds) - Left joystick position
        xLeftStick = utils.calcInputWithDeadzone(decodeDS4.get_xLeftStick(ds4Report), settings['rDeadzone'])
        yLeftStick = utils.calcInputWithDeadzone(decodeDS4.get_yLeftStick(ds4Report), settings['rDeadzone'])
        xFocusTarget = utils.clamp(xFocusTarget + (dt * settings['vPan'] / rZoom * xLeftStick),
                                   wPhotoPanel / 2 / rZoomTarget,
                                   photo.wOriginal - (wPhotoPanel / 2 / rZoomTarget))
        yFocusTarget = utils.clamp(yFocusTarget + (dt * settings['vPan'] / rZoom * yLeftStick),
                                   hPhotoPanel / 2 / rZoomTarget,
                                   photo.hOriginal - (hPhotoPanel / 2 / rZoomTarget))

        # Toggle cull photo (move to/from the cull folder) - X button
        if decodeDS4.get_buttonX(ds4Report):
            if not BPressedCull:
                utils.toggleCullStatus(index, photoPaths, auxFilePaths, photosFolder, cullFolder)
                # Update controls text
                controlsTextList[indexCull][0] = utils.convertCaps(controlsTextList[indexCull][0],
                                                                   utils.isCull(photoPaths[index], cullFolder))
                controlsTextList[indexFav][0] = utils.convertCaps(controlsTextList[indexFav][0],
                                                                  utils.isFav(photoPaths[index], favsFolder))
                # Flag to redraw GUI
                BUpdateText = True
                BUpdateSort = True
                # Auto-advance to next photo
                if BAutoAdvance:
                    index = utils.getNextIndex(index, True, BAutoAdvance, photoPaths, cullFolder)
            BPressedCull = True
        else:
            BPressedCull = False

        # Toggle mark photo as favourite (move to/from the favourites folder) - Circle button
        if decodeDS4.get_buttonCirc(ds4Report):
            if not BPressedFav:
                utils.toggleFavStatus(index, photoPaths, auxFilePaths, photosFolder, favsFolder)
                # Update controls text
                controlsTextList[indexCull][0] = utils.convertCaps(controlsTextList[indexCull][0],
                                                                   utils.isCull(photoPaths[index], cullFolder))
                controlsTextList[indexFav][0] = utils.convertCaps(controlsTextList[indexFav][0],
                                                                  utils.isFav(photoPaths[index], favsFolder))
                # Flag to redraw GUI
                BUpdateText = True
                BUpdateSort = True
                # Auto-advance to next photo
                if BAutoAdvance:
                    index = utils.getNextIndex(index, True, BAutoAdvance, photoPaths, cullFolder)
            BPressedFav = True
        else:
            BPressedFav = False

        # Toggle keep zoom/pan - Square button
        if decodeDS4.get_buttonSquare(ds4Report):
            if not BPressedKeepZoomPan:
                BKeepZoomPan = not BKeepZoomPan
                # Update controls text
                controlsTextList[indexKeepZoomPan][0] = utils.convertCaps(controlsTextList[indexKeepZoomPan][0],
                                                                          BKeepZoomPan)
                # Flag to redraw GUI
                BUpdateText = True
            BPressedKeepZoomPan = True
        else:
            BPressedKeepZoomPan = False

        # Toggle auto-advance - Triangle button
        if decodeDS4.get_buttonTri(ds4Report):
            if not BPressedAutoAdvance:
                BAutoAdvance = not BAutoAdvance
                # Update controls text
                controlsTextList[indexAutoAdvance][0] = utils.convertCaps(controlsTextList[indexAutoAdvance][0],
                                                                          BAutoAdvance)
                # Flag to redraw GUI
                BUpdateText = True
                # Auto-advance on current photo if it is culled
                if BAutoAdvance:
                    index = utils.getNextIndex(index - 1, True, BAutoAdvance, photoPaths, cullFolder)
            BPressedAutoAdvance = True
        else:
            BPressedAutoAdvance = False

        # Quit - T-Pad button or photo index < 0
        if decodeDS4.get_buttonTPad(ds4Report) or index < 0:
            print("Quitting GUI")
            BQuit = True

        # ------------------------------------------------------------------------------------------------------------ #

        # Flagged to update text
        if BUpdateText:
            BUpdateText = False
            # Update text content
            text = utils.genText(photo.infoTextList, controlsTextList)
            textPanel.configure(text=text)
            # Update padding to 2x character width
            wPad = 2 * textPanel.winfo_reqwidth() / max([len(line) for line in text.split('\n')])
            textPanel.configure(padx=wPad, pady=wPad)
            # Calculate new text panel width and height
            wTextPanelNew = textPanel.winfo_reqwidth()
            hTextPanelNew = textPanel.winfo_reqheight()
            # Update GUI flag if text panel width changed
            if wTextPanel != wTextPanelNew or hTextPanel != hTextPanelNew:
                BUpdateImage = True
                BUpdateSort = True
            # Update panel dimensions
            wTextPanel = wTextPanelNew
            hTextPanel = hTextPanelNew - wPad
            wPhotoPanel = wWindow - wTextPanel
            hPhotoPanel = hWindow
            wSortPanel = wTextPanel
            hSortPanel = hWindow - hTextPanel - wPad

        # ------------------------------------------------------------------------------------------------------------ #

        # Flagged to update image, or mismatched zoom or focus coordinates
        if BUpdateImage or rZoom != rZoomTarget or xFocus != xFocusTarget or yFocus != yFocusTarget:
            BUpdateImage = False
            rZoom = rZoomTarget
            xFocus = xFocusTarget
            yFocus = yFocusTarget
            # Get Tk compatible photo, cropped and resized for the display area and zoom ratio
            tkPhoto = photo.getTkPhoto(rZoom, xFocus, yFocus, wPhotoPanel, hPhotoPanel)
            # Delete and redraw photo panel image
            photoPanel.delete(photoPanelImageID)
            photoPanelImageID = photoPanel.create_image(wPhotoPanel / 2, hPhotoPanel / 2, image=tkPhoto)

        # ------------------------------------------------------------------------------------------------------------ #

        # Flagged to update sort status
        if BUpdateSort:
            BUpdateSort = False
            # Update sort text content
            if utils.isCull(photoPaths[index], cullFolder):
                text = '⌫'
            elif utils.isFav(photoPaths[index], favsFolder):
                text = '♥'
            else:
                text = ' '
            sortPanel.configure(text=text)
            # Binary search to resize the font and padding to fill the sort panel
            lbFontSize = 1
            ubFontSize = 0
            while ubFontSize - lbFontSize != 1:
                fontSize = lbFontSize * 2 if lbFontSize > ubFontSize else (ubFontSize + lbFontSize) // 2
                sortPanel.configure(font=('PT Sans', fontSize, 'bold'))
                if sortPanel.winfo_reqwidth() <= wSortPanel and sortPanel.winfo_reqheight() <= hSortPanel:
                    lbFontSize = fontSize
                else:
                    ubFontSize = fontSize

        # ------------------------------------------------------------------------------------------------------------ #

        # Place panels
        textPanel.place(x=wWindow - wTextPanel, width=wTextPanel, height=hTextPanel)
        photoPanel.place(width=wPhotoPanel, height=hPhotoPanel)
        sortPanel.place(x=wWindow - wTextPanel, y=hTextPanel, width=wSortPanel, height=hSortPanel)

        # Process GUI events
        window.update()

        # ------------------------------------------------------------------------------------------------------------ #

        # FPS limiter
        t = time.time()
        if (tSleep := tNext - t) > 0:
            tNext += dtTarget
            dt = dtTarget
            time.sleep(tSleep)
        else:
            dt = -tSleep + dtTarget
            tNext = t + dtTarget

        print(f"{' ' * 20}{dt:.3f}")

except tkinter.TclError as e:
    print("GUI closed")
