# InvenTree Part Visibility

> **Replaced by [Parts Sheet](https://github.com/damatter/inventree-parts-sheet).** Its
> **Visible** column and **Sync to website** button do the same job on the same Active
> flag. This plugin is kept working but is no longer needed.

Part Visibility provides one visual screen for reviewing every InvenTree part
and changing its native **Active** flag. It is designed for installations which
use that flag to decide whether a part appears on an external website.

## Features

- Large 144 px part thumbnails with click-to-enlarge originals.
- Search across part name, IPN, description, revision, keywords, and category.
- Hierarchical category filtering, optionally including child categories.
- Filters for all, active, and inactive parts.
- Sorting by name, IPN, category, revision, creation date, or visibility state.
- 25, 50, or 100 parts per page.
- A large one-click **Shown on website / Hidden from website** toggle on every
  unlocked part.
- A prominent **Sync to Website** button which securely queues the catalog
  Lambda without waiting for it to finish.
- One best-effort background sync when the user leaves after changing parts,
  with the normal hourly AWS schedule remaining as a fallback.
- Native InvenTree Part view/change permissions are enforced.
- Locked parts are visible but cannot be changed.
- Dashboard and spotlight-search shortcuts for quick access.
- No plugin database tables or migrations.

> Important: this plugin changes InvenTree's real `Part.active` field. If that
> field is used for anything besides website visibility, those workflows will
> see the same change.

## Install or update in InvenTree

Use this pinned source URL in the plugin installer:

```text
git+https://github.com/damatter/inventree-part-visibility.git@0.3.0
```

The equivalent `plugins.txt` entry is:

```text
inventree-part-visibility @ git+https://github.com/damatter/inventree-part-visibility.git@0.3.0
```

Leave InvenTree's separate version field blank because the Git tag pins the
release. After installation, run the normal `invoke update` workflow and
restart the InvenTree server and worker containers.

Enable these integrations in InvenTree before reloading plugins:

- **Plugin URL Integration**
- **Plugin UI Integration**

Open the page directly at `/plugin/part-visibility/`, search for **Website
Parts** with InvenTree's spotlight search, or add the optional **Website Parts**
dashboard shortcut.

To add the dashboard button, open the InvenTree dashboard menu, choose **Add
widget**, search for **Website Parts**, and add it. The button uses the same
dashboard integration and layout as the Reporting plugin.

Users need the native Part **view** role to open the page and the native Part
**change** role to use the toggles. Superusers retain full access.

## Website sync configuration

The manual sync is configured entirely through the InvenTree server
environment. The AWS credentials must belong to a dedicated IAM identity with
only `lambda:InvokeFunction` permission on the catalog function. Do not store
the secret key in plugin settings or source control.

```env
AWS_ACCESS_KEY_ID=replace-with-the-dedicated-key
AWS_SECRET_ACCESS_KEY=replace-with-the-dedicated-secret
AWS_DEFAULT_REGION=ca-central-1
WEBSITE_SYNC_LAMBDA_ARN=arn:aws:lambda:ca-central-1:ACCOUNT_ID:function:dicor-catalog-sync
```

Recreate the InvenTree server container after changing its environment; a
plain container restart does not load new environment values. The plugin sends
an asynchronous Lambda invocation and reports **Sync queued**. The existing
hourly schedule remains unchanged. The exit-time request uses the browser's
background-delivery mechanism and is necessarily best-effort, so it does not
replace the hourly fallback.

## Compatibility

Version 0.3.0 runs on InvenTree 1.3.2 through 1.8.x and has been checked against
the 1.3.5 and 1.8.0 Part model, category tree, image helpers, permissions, URL mixin, and UI mixin.

## Development

```console
python -m unittest discover -s tests -v
python -m ruff check .
python -m build
```
