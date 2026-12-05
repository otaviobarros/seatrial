
import os as _os

# Git in the tests reads no user or system configuration: a developer's global config, such as
# commit signing through an SSH agent, must not fail or change a test. Trials isolate Git the same way.
_os.environ['GIT_CONFIG_GLOBAL'] = _os.devnull
_os.environ['GIT_CONFIG_NOSYSTEM'] = '1'
