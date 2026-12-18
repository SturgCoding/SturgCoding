"""
Everything on the datasheet that is about *me* lives here; datasheet.py only handles layout.

Privacy rule for this file: it is published on a public profile, so nothing goes in
here that isn't already public on sturg.uk. No personal email, no birthday, no
year of study, no location beyond what the site already says.
"""

PART_NUMBER = 'STURG-EE26'
ROLE = 'Electronic Engineer'
TAGLINE = 'circuit design, PCB layout and embedded firmware'

# Max 6 lines, ~48 characters each to fit the right-hand column.
FEATURES = [
    'Hierarchical schematics in KiCad and Altium',
    'PCB layout, design reuse and sheet-by-sheet review',
    'Formula Student electronics with SUFST',
    'Python and C/C++ for tooling and firmware',
    'Version-controlled hardware',
    'Privacy-first: open-source tools, open reasoning',
]

# DIP-16 pin labels, in pin order (1-8 down the left side, 9-16 up the right).
# Keep each label to 10 characters or fewer (monospace, 12px).
# Any pins you leave out are drawn as "NC" (no connect).
PINS = [
    # left side, top to bottom (pins 1-8): inputs -- the tools
    'VCC', 'KICAD', 'ALTIUM', 'SCHEMATIC', 'PYTHON', 'C/C++', 'GIT', 'LINUX',
    # right side, bottom to top (pins 9-16): outputs -- what comes out
    'OSS', 'PRIVACY', 'F1', 'SUFST', 'SENSORS', 'FIRMWARE', 'PCB', 'GND',
]

LINKS = ['sturg.uk', 'github.com/SturgCoding']
DISCLAIMER = 'Not rated for use in life-support systems.'
