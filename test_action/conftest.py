import pytest
from appium import webdriver
from appium.options.android import UiAutomator2Options
from appium.options.ios import XCUITestOptions
from root_obj.login_page_obj import swaglabs_home
from root_obj.main_page_obj import swaglabs_main_page
from utility.wait import Wait
from root_obj.cart_page_obj import cart_page
import subprocess # 연결기기 탐색
from datetime import datetime # 스크린샷 자동으로 남기기
import os
import allure

def pytest_addoption(parser):
    parser.addoption("--platform", default="android", choices=["android", "ios"])


def get_ios_udid():
    # 실기기가 있으면 실기기, 없으면 부팅된 시뮬레이터
    r = subprocess.run(["idevice_id", "-l"], capture_output=True, text=True)
    real = r.stdout.split() if r.returncode == 0 else []
    if real:
        return real[0]
    out = subprocess.run(["xcrun", "simctl", "list", "devices", "booted", "--json"],
                         capture_output=True, text=True, check=True)
    booted = [d["udid"] for devs in json.loads(out.stdout)["devices"].values()
              for d in devs if d["state"] == "Booted"]
    if not booted:
        raise RuntimeError("연결된 iOS 기기나 부팅된 시뮬레이터가 없습니다.")
    return booted[0]

def get_connected_device(): # 연결된 기기 자동 탐색
    result = subprocess.run(
        ["adb", "devices"],
        capture_output=True,
        text=True,
        check=True
    )

    devices = []

    for line in result.stdout.splitlines()[1:]:
        if "\tdevice" in line:
            devices.append(line.split("\t")[0])

    if not devices:
        raise RuntimeError("연결된 Android 기기가 없습니다.")

    if len(devices) > 1:
        raise RuntimeError(
            f"Android 기기가 여러 대 연결되어 있습니다: {devices}"
        )

    return devices[0]

@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()

    # 실제 테스트 수행(call) 단계에서 실패했을 때만 캡처
    if report.when == "call" and report.failed:

        driver = None

        # 현재 테스트 클래스에 저장된 Appium driver 가져오기
        if item.instance and hasattr(item.instance, "driver"):
            driver = item.instance.driver

        if driver:
            os.makedirs("screenshots", exist_ok=True)

            now = datetime.now().strftime("%Y%m%d_%H%M%S")
            file_name = f"screenshots/{item.name}_{now}.png"

            driver.save_screenshot(file_name)

            # ⭐ Allure 리포트에 실패 스크린샷 첨부
            allure.attach.file(
                file_name,
                name="Failure Screenshot",
                attachment_type=allure.attachment_type.PNG
            )

            print(f"\n📸 실패 스크린샷 저장: {file_name}")

def build_options(platform):
    if platform == "android":
        o = UiAutomator2Options()
        o.platform_name = "Android"
        o.automation_name = "UIAutomator2"
        o.udid = get_connected_device()
        o.app_package = "com.swaglabsmobileapp"
        o.app_activity = "com.swaglabsmobileapp.SplashActivity"
        return o
    o = XCUITestOptions()
    o.platform_name = "iOS"
    o.automation_name = "XCUITest"
    o.udid = get_ios_udid()
    o.bundle_id = "com.saucelabs.SwagLabsMobileApp"   # 설치된 앱의 번들 ID로 확인 필요
    # 실기기일 때만 필요:
    # o.set_capability("xcodeOrgId", "내 팀 ID")
    # o.set_capability("xcodeSigningId", "iPhone Developer")
    # o.set_capability("updatedWDABundleId", "com.내이름.WebDriverAgentRunner")
    return o


@pytest.fixture(scope="class")
def setup(request):
    platform = request.config.getoption("platform")

    driver = webdriver.Remote("http://127.0.0.1:4723", options=build_options(platform))
    driver.implicitly_wait(10)

    request.cls.driver = driver
    request.cls.platform = platform
    request.cls.swag = swaglabs_home(driver)
    request.cls.swag_home = swaglabs_main_page(driver)
    request.cls.wait = Wait(driver)
    request.cls.cart = cart_page(driver)

    yield driver

    driver.quit()