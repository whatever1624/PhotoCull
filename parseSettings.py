"""
Parse settings from INI file
"""
import configparser


def parseSettings(settingsFileName):
    """Parse settings INI file into a dictionary"""
    # Instantiate case-sensitive config parser and read settings file
    settingsParser = configparser.ConfigParser()
    settingsParser.optionxform = lambda option: option
    settingsParser.read(settingsFileName)

    # Parse all settings into a dictionary
    settings = {}
    for section in settingsParser.sections():
        for key, val in settingsParser.items(section):
            settings[key] = val

    # Format non-string settings to their correct format
    trueStrings = ('true', '1', 'yes')
    # File settings
    settings['photoFileExts'] = settings['photoFileExts'].lower().replace(' ', '').split(',')
    # Control settings
    settings['ds4VendorID'] = int(settings['ds4VendorID'], 16)
    settings['ds4ProductID'] = int(settings['ds4ProductID'], 16)
    settings['rZoomJump'] = float(settings['rZoomJump'])
    settings['rZoomMax'] = max(settings['rZoomJump'], float(settings['rZoomMax']))
    settings['vZoom'] = float(settings['vZoom'])
    settings['vPan'] = float(settings['vPan'])
    settings['rDeadzone'] = float(settings['rDeadzone'])
    # Initial toggle states
    settings['BKeepZoomPan'] = True if settings['BKeepZoomPan'].lower() in trueStrings else False
    settings['BAutoAdvance'] = True if settings['BAutoAdvance'].lower() in trueStrings else False
    # GUI settings
    settings['wWindow'] = int(settings['wWindow'])
    settings['hWindow'] = int(settings['hWindow'])
    settings['infoFontSize'] = int(settings['infoFontSize'])
    settings['textColour'] = '#' + settings['textColour']
    settings['backgroundColour'] = '#' + settings['backgroundColour']
    # Performance settings
    settings['fpsLimit'] = float(settings['fpsLimit'])

    return settings


if __name__ == "__main__":

    settingsFileName = "settings.ini"
    settings = parseSettings(settingsFileName)

    wCol = 20
    for k, v in settings.items():
        print(f"{k}{' ' * (wCol - len(k))}{v}")

    exit()
