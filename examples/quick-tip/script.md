# Git stash leaves files behind

*About 25 seconds, 5 scenes*

For people who use Git every day.

## The hook

The title, "Git stash leaves files behind", large.

> Git stash doesn't put everything away.

## The mistake

Three lines in a terminal: `git stash`, then `git status --short`, which still lists `notes.py`.
That line lights up.

> Say you stash your work, to try something else.
> A new file, like this one, stays right where it was.

## The fix

The same terminal, now with `git stash -u`. Nothing is left on the list.

> Add dash U, and your new files go too.
> The U is for untracked: files that Git doesn't know yet.

## Remember

The command, `git stash -u`, large, and "Takes new files too".

> So next time, stash with dash U.

## Closing screen

Your name, logo and links.

> Thanks for watching.
