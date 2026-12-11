"""
General helper functions
"""
import os


def wrap(x, lowerBound, upperBound):
    """Wraps value between the lower (inclusive) and upper (exclusive) bounds"""
    return lowerBound + ((x - lowerBound) % (upperBound - lowerBound))


def clamp(x, lowerBound, upperBound):
    """Clamps value to be between the lower and upper bounds, or to average of the bounds if they are out of order"""
    return max(lowerBound, min(x, upperBound)) if lowerBound < upperBound else (lowerBound + upperBound) / 2


def convertCaps(string, BCaps):
    """Converts a string to full caps, or lowercase except the first character, based on the BCaps argument"""
    if BCaps:
        string = string.upper()
    else:
        string = string[0].upper() + string[1:].lower()
    return string


def calcInputWithDeadzone(rInput, rDeadzone):
    """Calculate input with deadzone"""
    return max(0, (abs(rInput) - rDeadzone)) / (1 - rDeadzone) * (1 if rInput > 0 else -1)


def getFileNameMinusExt(filePath):
    """Get file name minus the extension (e.g. file/path/IMG_9672.HEIC -> IMG_9672)"""
    name = os.path.split(filePath)[-1]
    return name[:name.rfind('.')]


def movePhotoAuxFiles(index, newFolder, photoPaths, auxFilePaths):
    """Move photo and auxiliary files to the new folder, updating their entries in photoPaths and auxFilePaths"""
    # Move photo and update photoPaths entry
    newPhotoPath = os.path.join(newFolder, os.path.split(photoPaths[index])[-1])
    os.rename(photoPaths[index], newPhotoPath)
    photoPaths[index] = newPhotoPath

    # Move auxiliary files and update auxFilePaths entry
    for i in range(len(auxFilePaths[index])):
        newAuxFilePath = os.path.join(newFolder, os.path.split(auxFilePaths[index][i])[-1])
        os.rename(auxFilePaths[index][i], newAuxFilePath)
        auxFilePaths[index][i] = newAuxFilePath


def isCull(photoPath, cullFolder):
    """Get whether the photo is culled (i.e. inside the cull folder)"""
    return photoPath.startswith(cullFolder)


def isFav(photoPath, favsFolder):
    """Get whether the photo is marked as favourite (i.e. inside the favourites folder)"""
    return photoPath.startswith(favsFolder)


def toggleCullStatus(index, photoPaths, auxFilePaths, photosFolder, cullFolder):
    """Move photo and auxiliary files to/from the cull folder, updating entries in photoPaths and auxFilePaths"""
    # Get current status and generate new folder path
    BCull = isCull(photoPaths[index], cullFolder)
    newFolder = photosFolder if BCull else cullFolder

    # Move photo and auxiliary files, updating their entries in photoPaths and auxFilePaths
    movePhotoAuxFiles(index, newFolder, photoPaths, auxFilePaths)


def toggleFavStatus(index, photoPaths, auxFilePaths, photosFolder, favsFolder):
    """Move photo and auxiliary files to/from the favourites folder, updating entries in photoPaths and auxFilePaths"""
    # Get current status and generate new folder path
    BFav = isCull(photoPaths[index], favsFolder)
    newFolder = photosFolder if BFav else favsFolder

    # Move photo and auxiliary files, updating their entries in photoPaths and auxFilePaths
    movePhotoAuxFiles(index, newFolder, photoPaths, auxFilePaths)


def getNextIndex(index, BForward, BAutoAdvance, photoPaths, cullFolder):
    """Get next photo index, considering the direction, whether to auto-advance over culled photos, and wrapping"""
    NPhotos = len(photoPaths)
    direction = 1 if BForward else -1

    for i in range(NPhotos):
        index = wrap(index + direction, 0, NPhotos)
        if not BAutoAdvance or not isCull(photoPaths[index], cullFolder):
            break
    else:
        print("0 undeleted photos")
        index = -1

    return index


def genText(infoTextList, controlsTextList, BShareColWidth = True):
    """Generate text for text widget"""
    # Calculate first column width
    wColInfo = 1 + max([len(line[0]) for line in infoTextList])
    wColControls = 1 + max([len(line[0]) for line in controlsTextList])
    if BShareColWidth:
        wColMax = max(wColInfo, wColControls)
        wColInfo = wColMax
        wColControls = wColMax

    # Generate text sections
    infoTextLines = [f"{line[0]}{' ' * (wColInfo - len(line[0]))}{line[1]}" for line in infoTextList]
    controlsTextLines = [f"{line[0]}{' ' * (wColControls - len(line[0]))}{line[1]}" for line in controlsTextList]

    # Create full text with divider
    maxLineLen = max([len(line) for line in infoTextLines + controlsTextLines])
    text = "\n".join(infoTextLines)
    text += "\n\n" + '—' * maxLineLen + "\n\n"
    text += "\n".join(controlsTextLines)
    text += "\n\n" + '—' * maxLineLen

    return text
