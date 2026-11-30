import os

# Baked pictures aren't kept between test runs (client/bakecache.py): the
# tests bake them, and write nothing to your home folder.
os.environ["OK_DOOMER_BAKE_CACHE"] = "off"

from ok_doomer.client.headless import use_dummy_video

use_dummy_video()
