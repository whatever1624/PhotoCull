"""
Class for photo with photo operation methods
"""
# Python standard libraries
import os
import math

# External libraries
import exif
import plum.exceptions
from pillow_heif import register_heif_opener
from PIL import ExifTags, Image, ImageOps, ImageTk
register_heif_opener()

# Project python modules
import utils

# High-quality resampling filter
RESAMPLE_HQ = Image.Resampling.MKS2021

# LOD ratios and number of LOD ratios
LOD_RATIOS = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]
N_LOD_RATIOS = len(LOD_RATIOS)


def getExifDictPillow(photoPath):
    """Get exif dictionary using pillow"""
    photo = Image.open(photoPath)
    return {ExifTags.TAGS[k]: (v.strip() if isinstance(v, str) else v)
            for k, v in (dict(photo.getexif()) | photo.getexif().get_ifd(0x8769)).items() if k in ExifTags.TAGS}


def getDateTimeFast(photoPath):
    """Get the datetime (original) of the photo without going through the slow class initialisation"""
    try:
        with open(photoPath, "rb") as f:
            photoExif = exif.Image(f)
            datetime = photoExif.datetime_original
    except plum.exceptions.UnpackError:
        # Unsupported file type (probably HEIC), use pillow to read exif and hope it works
        datetime = getExifDictPillow(photoPath)['DateTimeOriginal']
    return datetime


def rotatePhoto(photoPath, BClockwise):
    """Modify exif orientation data to rotate the photo clockwise (only if supported by the exif library)"""
    orientationsCW = (1, 6, 3, 8)
    direction = 1 if BClockwise else -1
    try:
        # Read exif data
        with open(photoPath, "rb") as f:
            photoExif = exif.Image(f)

        # Modify orientation
        indexOrientation = orientationsCW.index(int(photoExif.orientation))
        photoExif.orientation = orientationsCW[utils.wrap(indexOrientation + direction, 0, 4)]

        # Write modified exif data
        with open(photoPath, 'wb') as f:
            f.write(photoExif.get_file())
    except plum.exceptions.UnpackError:
        # Unsupported file type
        print(f"Unsupported file type '.{photoPath.split('.')[-1]}' for modifying photo rotation")


class Photo:
    """Class to store the photo and handle photo operations"""
    def __init__(self, index, photoPaths):
        """Initialise photo"""
        if index is None or photoPaths is None:
            # Dummy object
            pass
        else:
            # Load photo
            self.original = ImageOps.exif_transpose(Image.open(photoPaths[index]))

            # Get photo file name
            self.name = os.path.split(photoPaths[index])[-1]

            # Get width, height and aspect ratio
            self.wOriginal = self.original.width
            self.hOriginal = self.original.height
            self.rAspectOriginal = self.wOriginal / self.hOriginal

            # Create LODs list - populated by calcLODsLazy()
            self.LODs = []

            # Read exif data to a dictionary
            self.photoExifDict = getExifDictPillow(photoPaths[index])

            # Generate info text
            blankLine = ["", ""]
            self.infoTextList = [
                [f"Photo ({index + 1}/{len(photoPaths)}):", self.name],
                blankLine,
                ["Date:", self.photoExifDict['DateTimeOriginal'].split(' ')[0].replace(':', '-')],
                ["Time:", self.photoExifDict['DateTimeOriginal'].split(' ')[1]],
                blankLine,
                ["Camera:", f"{self.photoExifDict['Make']} {self.photoExifDict['Model']}"],
                ["Lens:", self.photoExifDict['LensModel']],
                ["Dimensions:", f"{self.wOriginal} x {self.hOriginal} " +
                                f"({float(self.wOriginal * self.hOriginal * 1e-6):.3} MP)"],
                ["Exposure:", f"{'+' if float(self.photoExifDict['ExposureBiasValue']) >= 0 else ''}" +
                              f"{self.photoExifDict['ExposureBiasValue']}"],
                blankLine,
                ["ISO:", f"{self.photoExifDict['ISOSpeedRatings']}"],
                ["Aperture:", f"f/{self.photoExifDict['FNumber']}"],
                ["Shutter speed:", f"{self.photoExifDict['ExposureTime']}\""
                                   if float(self.photoExifDict['ExposureTime']) >= 1
                                   else f"1/{round(1 / float(self.photoExifDict['ExposureTime']))}"],
                blankLine,
                ["Focal length:", f"{float(self.photoExifDict['FocalLength']):.0f} mm"],
            ]

    def calcLODsLazy(self):
        """Calculate 1 LOD (that hasn't yet been generated), return the ratio calculated (0 if nothing generated)"""
        # Find index of next ungenerated LOD
        index = len(self.LODs)

        # Create LOD
        if index < N_LOD_RATIOS:
            r = LOD_RATIOS[index]
            size = (round(self.wOriginal * r), round(self.hOriginal * r))
            self.LODs.append([self.original.resize(size, resample=RESAMPLE_HQ), r])
        else:
            r = False

        return r

    def getTkPhoto(self, rZoom, xFocus, yFocus, wPhotoPanel, hPhotoPanel):
        """Transform (translate and crop) photo to the displayed region, then convert for Tk compatibility"""
        # Get appropriate reference photo - low-res if zoomed out, original otherwise
        for photo, r in self.LODs:
            if rZoom <= r:
                rRef = r
                break
        else:
            photo = self.original
            rRef = 1

        # Calculate (original) coordinates of the displayed region
        wZoomedHalf = wPhotoPanel / rZoom / 2
        hZoomedHalf = hPhotoPanel / rZoom / 2
        xDisplayedLeft = max(xFocus - wZoomedHalf, 0)
        yDisplayedTop = max(yFocus - hZoomedHalf, 0)
        xDisplayedRight = min(xFocus + wZoomedHalf, self.wOriginal)
        yDisplayedBottom = min(yFocus + hZoomedHalf, self.hOriginal)

        # TODO: Prefer a single-step transform for all, but pillow doesn't support high quality resampling for this
        if len(self.LODs) == 0:
            # No LODs, decimate to half-resolution, then use full quality crop, resize, transform
            # Decimate to half-resolution
            photo = self.original.reduce(2)
            rRef = 0.5

            # Crop to displayed region (coordinates rounded to the outer pixel)
            xDisplayedLeftRounded = math.floor(xDisplayedLeft)
            yDisplayedTopRounded = math.floor(yDisplayedTop)
            xDisplayedRightRounded = math.ceil(xDisplayedRight)
            yDisplayedBottomRounded = math.ceil(yDisplayedBottom)
            photo = photo.crop((xDisplayedLeftRounded * rRef, yDisplayedTopRounded * rRef,
                                xDisplayedRightRounded * rRef, yDisplayedBottomRounded * rRef))

            # Resize for zoom ratio - use NEAREST if individual pixels can be resolved, otherwise high quality resample
            wResize = round((xDisplayedRightRounded - xDisplayedLeftRounded) * rZoom)
            hResize = round((yDisplayedBottomRounded - yDisplayedTopRounded) * rZoom)
            photo = photo.resize((wResize, hResize), resample=RESAMPLE_HQ if rZoom < 2 else Image.Resampling.NEAREST)

            # Transform displayed region to photo panel
            wPhoto = min(wResize, wPhotoPanel)
            hPhoto = min(hResize, hPhotoPanel)
            xOffset = (xDisplayedLeft - xDisplayedLeftRounded) * rZoom
            yOffset = (yDisplayedTop - yDisplayedTopRounded) * rZoom
            wDisplayed = xDisplayedRight - xDisplayedLeft
            hDisplayed = yDisplayedBottom - yDisplayedTop
            photo = photo.transform((wPhoto, hPhoto), Image.Transform.EXTENT,
                                    (xOffset, yOffset, xOffset + wDisplayed * rZoom, yOffset + hDisplayed * rZoom),
                                    resample=Image.Resampling.BICUBIC)
        else:
            # LOD available, use faster single-step transform (translate, crop, zoom) displayed region to photo panel
            wPhoto = min(round((xDisplayedRight - xDisplayedLeft) * rZoom), wPhotoPanel)
            hPhoto = round((yDisplayedBottom - yDisplayedTop) * rZoom)
            coords = (xDisplayedLeft * rRef, yDisplayedTop * rRef, xDisplayedRight * rRef, yDisplayedBottom * rRef)
            photo = photo.transform((wPhoto, hPhoto), Image.Transform.EXTENT, coords,
                                    resample=Image.Resampling.BICUBIC if rZoom < 2 else Image.Resampling.NEAREST)

        # Return Tk-compatible image
        return ImageTk.PhotoImage(photo)
