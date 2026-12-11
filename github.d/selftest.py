# github selftest runner: calls every t_* function of the selftest_* modules; any exception = failure.
import importlib, os, sys, traceback

MODULES = ("selftest_core", "selftest_setup", "selftest_router", "selftest_items", "selftest_pickers", "selftest_create", "selftest_verbs",
           "selftest_repos", "selftest_notifs", "selftest_workflows", "selftest_discussions", "selftest_projects", "selftest_packages")


def run():
    failed = total = 0
    for name in MODULES:
        mod = importlib.import_module(name)
        for fn_name in sorted(n for n in dir(mod) if n.startswith("t_")):
            total += 1
            try:
                getattr(mod, fn_name)()
            except BaseException:
                failed += 1
                print(f"FAIL {name}.{fn_name}", file=sys.stderr)
                print("".join(traceback.format_exc().splitlines(True)[-6:]), file=sys.stderr)
                if os.environ.get("GITHUB_FAILFAST"): sys.exit(1)
    print(f"github selftest: {total - failed}/{total} passed")
    if not failed: print("selftest ok")
    sys.exit(1 if failed else 0)
