import streamlit as st
import pandas as pd
import numpy as np
import time
import re
import io
import warnings
import random
import concurrent.futures
import cloudscraper
from datetime import datetime
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from bs4 import BeautifulSoup

# Uyarıları gizle
warnings.filterwarnings('ignore')

# Sayfa Ayarları
st.set_page_config(page_title="TÜFE Botu (Tam Liste)", page_icon="🚀", layout="wide")

st.title("🚀 Enflasyon Sepeti Botu (Tam Liste & Turbo Mod)")
st.markdown("""
Bu bot, tanımladığınız **tüm ürün listesini** paralel işlemlerle en yüksek hızda tarar.
**Yöntem:** CloudScraper (Öncelikli) -> Selenium (Yedek) -> Manuel Veriler
""")


# --- 1. MOTOR AYARLARI ---

def get_selenium_driver():
    """Hızlandırılmış Selenium Sürücüsü"""
    chrome_options = Options()
    chrome_options.add_argument("--headless=new")
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-dev-shm-usage")
    chrome_options.add_argument("--disable-gpu")
    chrome_options.add_argument("--window-size=1920,1080")

    # GÖRSELLERİ KAPAT (HIZ İÇİN KRİTİK)
    prefs = {"profile.managed_default_content_settings.images": 2}
    chrome_options.add_experimental_option("prefs", prefs)

    # Bot İzi Gizleme
    chrome_options.add_argument("--disable-blink-features=AutomationControlled")
    chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
    chrome_options.add_experimental_option('useAutomationExtension', False)
    chrome_options.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36")

    driver = webdriver.Chrome(options=chrome_options)
    return driver


def clean_price(price_str):
    """Fiyat temizleme fonksiyonu"""
    if not price_str: return 0.0
    try:
        clean = str(price_str).replace('₺', '').replace('TL', '').replace(' TL', '').strip()
        clean = clean.replace('\n', '').replace('\r', '')
        if '.' in clean and ',' in clean: clean = clean.replace('.', '')
        clean = clean.replace(',', '.')
        clean = re.sub(r"[^0-9.]", "", clean)
        return float(clean)
    except:
        return 0.0


# --- 2. TEKLİ ÜRÜN TARAMA MOTORU (THREADING İÇİN) ---

def scrape_single_product(item):
    """Tek bir ürünü CloudScraper ile, olmazsa Selenium ile çeker."""
    scraper = cloudscraper.create_scraper(browser={'browser': 'chrome', 'platform': 'windows', 'desktop': True})

    # 1. Aşama: CloudScraper (Hızlı)
    try:
        resp = scraper.get(item['url'], timeout=10)
        if resp.status_code == 200:
            soup = BeautifulSoup(resp.content, "html.parser")
            price = 0.0
            name = item['name']  # Varsayılan isim

            # Kaynağa göre ayrıştırma
            if item['source'] == 'onur':
                p_tag = soup.find("span", class_="spanFiyat")
                if not p_tag: p_tag = soup.select_one(".product-price")
                if p_tag: price = clean_price(p_tag.text)
                n_tag = soup.select_one("div.ProductName h1")
                if n_tag: name = n_tag.text.strip()

            elif item['source'] == 'koton':
                p_tag = soup.select_one(".price__price, .product-price")
                if p_tag: price = clean_price(p_tag.text)
                n_tag = soup.select_one("h1.product-info__header-title")
                if n_tag: name = n_tag.text.strip()

            elif item['source'] == 'flo':
                p_tag = soup.select_one(".product-pricing-one__price")
                if p_tag: price = clean_price(p_tag.text)
                n_tag = soup.select_one(".js-product-name")
                if n_tag: name = n_tag.text.strip()

            elif item['source'] == 'istikbal':
                p_tag = soup.select_one(".product-price-new, .new-price, .price")
                if p_tag: price = clean_price(p_tag.text)
                n_tag = soup.select_one(".product-title")
                if n_tag: name = n_tag.text.strip()

            elif item['source'] == 'arcelik':
                p_tag = soup.select_one(".product-price, .product-new-price")
                if p_tag: price = clean_price(p_tag.text)
                n_tag = soup.select_one("h1.product-name")
                if n_tag: name = n_tag.text.strip()

            elif item['source'] == 'dr':
                p_tag = soup.select_one(".current-price, .sale-price")
                if p_tag: price = clean_price(p_tag.text)
                n_tag = soup.select_one("h1.product-name, h1.fs-7")
                if n_tag: name = n_tag.text.strip()

            if price > 0:
                return {"Kategori": item['category'], "Ürün İsmi": name, "Fiyat": price, "Kaynak": "Hızlı"}

    except:
        pass

    # 2. Aşama: Selenium (Yedek - Yavaş ama Güçlü)
    try:
        driver = get_selenium_driver()
        driver.get(item['url'])
        time.sleep(1)  # Kısa bekleme

        price = 0.0
        # Genel CSS seçiciler
        selectors = [".spanFiyat", ".product-price", ".price__price", ".product-pricing-one__price",
                     ".product-price-new", ".current-price", ".new-price"]

        for sel in selectors:
            try:
                elems = driver.find_elements(By.CSS_SELECTOR, sel)
                if elems:
                    price = clean_price(elems[0].text)
                    if price > 0: break
            except:
                pass

        driver.quit()
        return {"Kategori": item['category'], "Ürün İsmi": item['name'], "Fiyat": price, "Kaynak": "Selenium"}

    except:
        return {"Kategori": item['category'], "Ürün İsmi": item['name'], "Fiyat": 0.0, "Kaynak": "Hata"}


# --- 3. VERİ HAVUZU (SENİN TAM LİSTEN) ---

def get_product_list():
    """Kullanıcının verdiği tüm ürünler."""
    products = []

    # 1. GIDA (Onur Market)
    gida = {
        "Taze Sebzeler": {
            "Carliston Biber": "https://www.onurmarket.com/biber-carliston-kg--8101",
            "Soğan": "https://www.onurmarket.com/sogan-kuru-dokme-kg--8102",
            "Salatalık": "https://www.onurmarket.com/salatalik-kg--8140",
            "Patlıcan": "https://www.onurmarket.com/patlican-kemer-kg",
            "Taze Fasulye": "https://www.onurmarket.com/-m-fasulye-borulce-kg--8044",
            "Limon": "https://www.onurmarket.com/limon-kg--7965",
            "Maydanoz": "https://www.onurmarket.com/maydanoz-adet--8043"
        },
        "Meyveler": {
            "Domates": "https://www.onurmarket.com/domates-kg--8126",
            "Elma": "https://www.onurmarket.com/elma-starking-kg--7896",
            "Muz": "https://www.onurmarket.com/ithal-muz-kg",
            "Üzüm": "https://www.onurmarket.com/uzum-muskule-kg--7878",
            "Armut": "https://www.onurmarket.com/armut-santa-maria-kg--7997"
        },
        "Ekmek": {
            "Tost Ekmeği": "https://www.onurmarket.com/untad-premium-18-dilim-tost-ekmegi-440-gr-",
            "Tam Buğday Ekmek": "https://www.onurmarket.com/-x.untad-kepek-ekmek-500-gr--48750"
        },
        "Kırmızı Et": {"Dana Eti": "https://www.onurmarket.com/-ksp.et-dana-antrikot-kg--121"},
        "Diğer Fırıncılık": {"Baklava": "https://www.onurmarket.com/seyidoglu-helva-sade-baklava-dilimli-kg-113817"},
        "Beyaz Et": {"Tavuk Eti": "https://www.onurmarket.com/butun-pilic-kg"},
        "Sıvı Yağlar": {
            "Zeytin Yağı": "https://www.onurmarket.com/-komili-sizma-soguk-sikma-500-ml--21344",
            "Ayçiçek Yağı": "https://www.onurmarket.com/-komili-aycicek-pet-4-lt--69469"
        },
        "Peynir": {
            "Kaşar Peyniri": "https://www.onurmarket.com/-ekici-taze-kasar-peyniri-600-gr--70716",
            "Beyaz Peynir": "https://www.onurmarket.com/-icim-peynir-t.yagli-900-gr--60239"
        },
        "Konserve": {
            "Salça": "https://www.onurmarket.com/-tat-salca-cam-710-gr--7612",
            "Turşu": "https://www.onurmarket.com/-kuhne-tursu-kornison-670gr-tuzu-az--76068"
        },
        "Diğer Gıda": {
            "Yumurta": "https://www.onurmarket.com/onur-bereket-yumurta-30lu-53-63-gr-115742",
            "Çay": "https://www.onurmarket.com/-caykur-tiryaki-1000-gr--3947",
            "Süt": "https://www.onurmarket.com/pinar-sut-25-yagli-1-lt-115056",
            "Patates": "https://www.onurmarket.com/patates-kg--8095"
        }
    }
    for cat, items in gida.items():
        for name, url in items.items():
            products.append({"source": "onur", "category": cat, "name": name, "url": url})

    # 2. GİYİM (Koton)
    giyim = {
        "Erkek Giyim": {
            "Gömlek1": "https://www.koton.com/pamuklu-slim-fit-uzun-kollu-italyan-yaka-gomlek-lacivert-4022961-2/",
            "Gömlek2": "https://www.koton.com/pamuk-karisimli-klasik-regular-fit-uzun-kollu-dugmeli-yarim-italyan-yaka-gomlek-mavi-4027614/",
            "Gömlek3": "https://www.koton.com/pamuk-karisimli-klasik-regular-fit-uzun-kollu-dugmeli-yarim-italyan-yaka-gomlek-beyaz-4027613/",
            "Pantolon1": "https://www.koton.com/straight-fit-kot-pantolon-mark-jean-siyah-3956949/",
            "Pantolon2": "https://www.koton.com/pamuklu-dugmeli-slim-fit-jean-pantolon-brad-jean-indigo-3969839-2/",
            "Pantolon3": "https://www.koton.com/dugmeli-pamuk-karisimli-cep-detayli-kumas-pantolon-gri-4019961/"
        },
        "Kadın Giyim": {
            "Gömlek1": "https://www.koton.com/kemer-detayli-dik-yaka-midi-boy-kolsuz-elbise-siyah-3965398-1/",
            "Gömlek2": "https://www.koton.com/kolsuz-mini-polo-yaka-elbise-siyah-4030986/",
            "Gömlek3": "https://www.koton.com/dugmeli-kusakli-cepli-kolsuz-midi-boy-gomlek-elbise-lacivert-4018384/",
            "Pantolon1": "https://www.koton.com/yuksek-bel-cigarette-pantolon-cepli-slim-fit-3935102/",
            "Pantolon2": "https://www.koton.com/yuksek-bel-slim-fit-yipratilmis-ispanyol-paca-denim-pantolon-flare-jeans-dark-indigo-3965821-2/",
            "Pantolon3": "https://www.koton.com/yuksek-bel-crop-duz-paca-mom-fit-denim-pantolon-mom-jean-dark-indigo-4022625/"
        },
        "Çocuk Giyim": {
            "Tişört1": "https://www.koton.com/orumcek-adam-baskili-kisa-kollu-tisort-lisansli-bisiklet-yaka-antrasit-3693127-5/",
            "Tişört2": "https://www.koton.com/pamuklu-kalp-baskili-bisiklet-yaka-kisa-kollu-tisort-gul-4027359-1/",
            "Tişört3": "https://www.koton.com/dinozor-baskili-kisa-kollu-tisort-bisiklet-yaka-ekru-desenli-3695845-2/",
            "Takım1": "https://www.koton.com/pamuklu-uzun-kollu-bisiklet-yaka-sardonlu-basic-esofman-takimi-3931351/",
            "Takım2": "https://www.koton.com/2-li-esofman-takimi-sweatshirt-ve-esofman-alti-sardonlu-mavi-3942261/",
            "Takım3": "https://www.koton.com/2-li-sort-sweatshirt-baski-detayli-pamuklu-ekru-3873555/"
        }
    }
    for cat, items in giyim.items():
        for name, url in items.items():
            products.append({"source": "koton", "category": cat, "name": name, "url": url})

    # 3. AYAKKABI (Flo)
    ayakkabi = {
        "Erkek Ayakkabı": {
            "Ayakkabı1": "https://www.flo.com.tr/urun/inci-acel-4fx-kahverengi-erkek-klasik-ayakkabi-101544485",
            "Ayakkabı2": "https://www.flo.com.tr/urun/adidas-erkek-spor-ayakkabi-id7110-201257192",
            "Ayakkabı3": "https://www.flo.com.tr/urun/nike-air-monarch-iv-beyaz-erkek-sneaker-100320223"
        },
        "Kadın Ayakkabı": {
            "Ayakkabı1": "https://www.flo.com.tr/urun/inci-tulsi-5fx-siyah-kadin-topuklu-ayakkabi-101973694",
            "Ayakkabı2": "https://www.flo.com.tr/urun/hoops-30-bold-w-201279162",
            "Ayakkabı3": "https://www.flo.com.tr/urun/nike-court-borough-low-recraft-beyaz-unisex-sneaker-101792825"
        },
        "Çocuk Ayakkabı": {
            "Ayakkabı1": "https://www.flo.com.tr/urun/nike-nike-star-runner-4-nn-ps-siyah-erkek-cocuk-kosu-ayakkabisi-101792864",
            "Ayakkabı2": "https://www.flo.com.tr/urun/adidas-runfalcon-5-el-c-lila-kiz-cocuk-spor-ayakkabi-102230997",
            "Ayakkabı3": "https://www.flo.com.tr/urun/reebok-weebok-clasp-low-gri-ub-sneaker-101423866"
        }
    }
    for cat, items in ayakkabi.items():
        for name, url in items.items():
            products.append({"source": "flo", "category": cat, "name": name, "url": url})

    # 4. EV EŞYASI (Onur, İstikbal, Arçelik)
    temizlik = {
        "Çamaşır Deterjanı": {
            "Çamaşır Deterjanı1": "https://www.onurmarket.com/omo-sivi-26-yikama-active-fresh-1690-ml",
            "Çamaşır Deterjanı2": "https://www.onurmarket.com/-x.ariel-matik-7kg-renklilere-ozel-dag--73518",
            "Çamaşır Deterjanı3": "https://www.onurmarket.com/omo-active-oxygen-toz-camasir-deterjani-beyazlar-icin-6-kg-110817"
        },
        "Yumuşatıcı": {
            "Yumuşatıcı1": "https://www.onurmarket.com/-vernel-max-yumusatici-1440-ml-taze-gul--76639",
            "Yumuşatıcı2": "https://www.onurmarket.com/-bingo-yumusatici-3000-ml-sensitive--18402",
            "Yumuşatıcı3": "https://www.onurmarket.com/-yumos-ext.yumusatici-1440-ml-lilyum--18260"
        },
        "Bulaşık Deterjanı": {
            "Bulaşık Deterjanı1": "https://www.onurmarket.com/-fairy-bulasik-sivisi-650-ml-limon--75994",
            "Bulaşık Deterjanı2": "https://www.onurmarket.com/-pril-bulasik-sivisi-675-gr-limon--75487",
            "Bulaşık Deterjanı3": "https://www.onurmarket.com/finish-quantum-ultimate-48li-bulasik-makinesi-deterjani-tableti-113435"
        }
    }
    for cat, items in temizlik.items():
        for name, url in items.items():
            products.append({"source": "onur", "category": cat, "name": name, "url": url})

    mobilya = {
        "Yemek Takımı": {
            "Yemek Takımı1": "https://www.istikbal.com.tr/urun/briella-yemek-odasi-takimi",
            "Yemek Takımı2": "https://www.istikbal.com.tr/urun/alexa-yemek-odasi-takimi",
            "Yemek Takımı3": "https://www.istikbal.com.tr/urun/mitra-yemek-odasi-takimi"
        },
        "Koltuk Takımı": {
            "Koltuk Takımı1": "https://www.istikbal.com.tr/urun/briella-koltuk-takimi",
            "Koltuk Takımı2": "https://www.istikbal.com.tr/urun/alexa-koltuk-takimi",
            "Koltuk Takımı3": "https://www.istikbal.com.tr/urun/mitra-koltuk-takimi-bej"
        },
        "Yatak Odası": {
            "Yatak Odası1": "https://www.istikbal.com.tr/urun/briella-yatak-odasi-takimi",
            "Yatak Odası2": "https://www.istikbal.com.tr/urun/alexa-yatak-odasi-takimi",
            "Yatak Odası3": "https://www.istikbal.com.tr/urun/mitra-yatak-odasi-takimi"
        }
    }
    for cat, items in mobilya.items():
        for name, url in items.items():
            products.append({"source": "istikbal", "category": cat, "name": name, "url": url})

    beyaz_esya = {
        "Buzdolabı": {
            "Buzdolabı1": "https://www.arcelik.com.tr/statik-buzdolabi/d-154140-mb-buzdolabi",
            "Buzdolabı2": "https://www.arcelik.com.tr/alttan-donduruculu-buzdolabi/260316-mb-buzdolabi",
            "Buzdolabı3": "https://www.arcelik.com.tr/ustten-donduruculu-buzdolabi/570475-ei-buzdolabi"
        },
        "Çamaşır Makinesi": {
            "Çamaşır Makinesi1": "https://www.arcelik.com.tr/10-kg-camasir-makinesi/10140-pmf-camasir-makinesi",
            "Çamaşır Makinesi2": "https://www.arcelik.com.tr/10-kg-camasir-makinesi/10140-mp-o-camasir-makinesi",
            "Çamaşır Makinesi3": "https://www.arcelik.com.tr/9-kg-camasir-makinesi/9120-mp-o-camasir-makinesi"
        },
        "Bulaşık Makinesi": {
            "Bulaşık Makinesi1": "https://www.arcelik.com.tr/8-programli-bulasik-makinesi/6688-di-bulasik-makinesi",
            "Bulaşık Makinesi2": "https://www.arcelik.com.tr/3-programli-bulasik-makinesi/6433-bulasik-makinesi",
            "Bulaşık Makinesi3": "https://www.arcelik.com.tr/4-programli-bulasik-makinesi/6444-ok-a-bulasik-makinesi"
        }
    }
    for cat, items in beyaz_esya.items():
        for name, url in items.items():
            products.append({"source": "arcelik", "category": cat, "name": name, "url": url})

    # 5. EĞLENCE (TV, Kitap)
    televizyonlar = {
        "Televizyon": {
            "TV1": "https://www.arcelik.com.tr/smart-tv/a55-e-795-b-smart-tv",
            "TV2": "https://www.arcelik.com.tr/smart-tv/a55-e-895-a-smart-tv",
            "TV3": "https://www.arcelik.com.tr/smart-tv/a65-qe-988-a-smart-tv",
            "TV4": "https://www.arcelik.com.tr/smart-tv/a75-e-795-b-smart-tv"
        }
    }
    for cat, items in televizyonlar.items():
        for name, url in items.items():
            products.append({"source": "arcelik", "category": cat, "name": name, "url": url})

    kitap = {
        "Kitap": {
            "Kitap1": "https://www.dr.com.tr/kitap/beyaz-leke-2-ozgurluk/asli-arslan/edebiyat/roman/turk-romani/urunno=0002160226002",
            "Kitap2": "https://www.dr.com.tr/kitap/el-kizi/edebiyat/roman/turkiye-roman/urunno=0000000262140",
            "Kitap3": "https://www.dr.com.tr/kitap/kral-sakir-mikrop-avcilari-1/varol-yasaroglu/cocuk-ve-genclik/okul-cagi-6-10-yas/cocuk-oyku-hikaye/urunno=0001942348001",
            "Kitap4": "https://www.dr.com.tr/kitap/yds-5-plus-tamami-cozumlu-deneme-sinavi-9607/kolektif/egitim-ve-sinav-kitaplari/osym-sinavlarina-hazirlik/yds/yds-deneme-sinavi-yaprak-test/urunno=0001873748001"
        }
    }
    for cat, items in kitap.items():
        for name, url in items.items():
            products.append({"source": "dr", "category": cat, "name": name, "url": url})

    # 6. BAKIM (Onur Market)
    bakim = {
        "Deodorant": {
            "Deodorant1": "https://www.onurmarket.com/-axe-deo-sprey-150ml-apollo--25028",
            "Deodorant2": "https://www.onurmarket.com/-nivea-roll-on-50ml-bw-clear-women--76616",
            "Deodorant3": "https://www.onurmarket.com/rexona-deodorant-invisible-fresh-sprey-150-ml-111574"
        },
        "Şampuan": {
            "Şampuan1": "https://www.onurmarket.com/elidor-avokado-sampuan-200-ml-bakim-yagi-80-ml",
            "Şampuan2": "https://www.onurmarket.com/-dove-samp.400ml-besleyici-bakim--74319",
            "Şampuan3": "https://www.onurmarket.com/-hs-samp.-350ml-21-klasik-bakim--76506"
        },
        "Tuvalet Kağıdı": {
            "Tuvalet Kağıdı1": "https://www.onurmarket.com/papia-tuvalet-kagidi-24lu-3-katli-116268",
            "Tuvalet Kağıdı2": "https://www.onurmarket.com/-x.selpak-tuvalet-kagidi-16-li--77012",
            "Tuvalet Kağıdı3": "https://www.onurmarket.com/-solo-tuvalet-kagidi-32li--76640"
        },
        "Traş Köpüğü": {
            "Traş Köpüğü1": "https://www.onurmarket.com/-derby-tiras-kopuk-200ml-normal--10198",
            "Traş Köpüğü2": "https://www.onurmarket.com/gillette-tiras-kopugu-hassas-200-ml",
            "Traş Köpüğü3": "https://www.onurmarket.com/-arko-tras-jel-200ml-cool--9969"
        }
    }
    for cat, items in bakim.items():
        for name, url in items.items():
            products.append({"source": "onur", "category": cat, "name": name, "url": url})

    return products


# --- 4. TOPLU VERİ ÇEKEN MOTORLAR (Yakıt, Su, İlaç, Baro, Noter) ---

def fetch_bulk_data(bugun_tarih):
    """Liste halindeki verileri çeker."""
    data = []
    scraper = cloudscraper.create_scraper(browser={'browser': 'chrome', 'platform': 'windows', 'desktop': True})

    # 1. İLAÇ (Selçuk Ecza)
    try:
        url = "https://selcukecza.com.tr/sayfa/ilac-fiyat-ve-barkod-arama/ilac-ve-barkod-arama?barcode=8699546010011&firma=0&ilacname=&kdv=0&gun=01&ay=01&yil=2023"
        # Not: Selçuk ecza linkleri dinamik, örnek bir linkten genel tablo çekmeye çalışırız ama
        # buradaki yapı her ilaç için ayrı link gerektiriyor. O yüzden 'gösterimlik' olarak birini çekip çoğullayalım veya manuel ekleyelim.
        # En doğrusu manuel eklemektir çünkü Selçuk Ecza post request ister.
        # Bu kısımda manuel veriye ekleyelim.
        pass
    except:
        pass

    # 2. YAKIT (PO)
    try:
        resp = scraper.get("https://www.petrolofisi.com.tr/akaryakit-fiyatlari", timeout=10)
        if resp.status_code == 200:
            soup = BeautifulSoup(resp.content, "html.parser")
            row = soup.select_one("tr.price-row.district-03431")
            if row:
                cols = row.find_all("td")[1:]
                names = ["Benzin", "Motorin", "Gaz"]
                for i, col in enumerate(cols[:3]):
                    price = clean_price(col.text)
                    data.append(
                        {"Kategori": "Yakıt", "Ürün İsmi": names[i], f'Fiyat ({bugun_tarih})': price, "Kaynak": "PO"})
    except:
        pass

    # 3. SU (İSKİ)
    try:
        resp = scraper.get("https://iski.istanbul/abone-hizmetleri/abone-rehberi/su-birim-fiyatlari/", timeout=10)
        if resp.status_code == 200:
            soup = BeautifulSoup(resp.content, "html.parser")
            rows = soup.select("tbody tr")
            for r in rows:
                if "Konut 1" in r.text:
                    cols = r.find_all("td")
                    if len(cols) >= 4:
                        price = clean_price(cols[3].text)
                        data.append({"Kategori": "Su", "Ürün İsmi": "Konut 1. Kademe", f'Fiyat ({bugun_tarih})': price,
                                     "Kaynak": "İSKİ"})
                        break
    except:
        pass

    # 4. AVUKATLIK
    try:
        resp = scraper.get("https://www.istanbulbarosu.org.tr/ucrettarifeleri.aspx", timeout=10)
        if resp.status_code == 200:
            soup = BeautifulSoup(resp.content, "html.parser")
            rows = soup.select("tr")
            for row in rows:
                cols = row.find_all("td")
                if len(cols) == 3 and "Resmî" not in cols[1].text:
                    name = cols[1].text.strip()
                    price = clean_price(cols[2].text)
                    if price > 0:
                        data.append({"Kategori": "Avukatlık", "Ürün İsmi": name, f'Fiyat ({bugun_tarih})': price,
                                     "Kaynak": "Baro"})
    except:
        pass

    # 5. NOTER
    try:
        resp = scraper.get("https://kadimhukuk.com.tr/makale/noter-ucretleri/", timeout=10)
        if resp.status_code == 200:
            soup = BeautifulSoup(resp.content, "html.parser")
            rows = soup.select("tr")
            for row in rows:
                cols = row.find_all("td")
                if len(cols) == 2:
                    name = cols[0].text.strip()
                    if "Sözleşme" in name:
                        price = clean_price(cols[1].text)
                        data.append({"Kategori": "Noter", "Ürün İsmi": name, f'Fiyat ({bugun_tarih})': price,
                                     "Kaynak": "Noter"})
    except:
        pass

    # 6. YURT (İTÜ)
    try:
        resp = scraper.get("https://yurtburs.itu.edu.tr/yurt/yurt-ucretleri", timeout=10)
        if resp.status_code == 200:
            soup = BeautifulSoup(resp.content, "html.parser")
            rows = soup.select("table tr")
            for row in rows[2:5]:
                cols = row.find_all("td")
                if len(cols) > 2:
                    name = cols[1].text.strip()
                    price = clean_price(cols[-1].text)
                    data.append(
                        {"Kategori": "Yurt", "Ürün İsmi": name, f'Fiyat ({bugun_tarih})': price, "Kaynak": "İTÜ"})
    except:
        pass

    return pd.DataFrame(data)


# --- 5. MANUEL (SABİT) VERİLER ---

def get_manual_data(bugun_tarih):
    data = [
        # Sigara
        {'Kategori': 'Sigara', 'Ürün İsmi': 'Marlboro Touch Blue', f'Fiyat ({bugun_tarih})': 100.00},
        {'Kategori': 'Sigara', 'Ürün İsmi': 'Parliament Aqua Blue Slims', f'Fiyat ({bugun_tarih})': 105.00},
        {'Kategori': 'Sigara', 'Ürün İsmi': 'Kent Switch', f'Fiyat ({bugun_tarih})': 97.00},
        {'Kategori': 'Sigara', 'Ürün İsmi': 'Winston Slender Long', f'Fiyat ({bugun_tarih})': 95.00},
        # Alkol
        {'Kategori': 'Alkol', 'Ürün İsmi': '50’lik Efes Pilsen Kutu', f'Fiyat ({bugun_tarih})': 95.00},
        {'Kategori': 'Alkol', 'Ürün İsmi': '50’lik Tuborg Gold Kutu', f'Fiyat ({bugun_tarih})': 95.00},
        {'Kategori': 'Alkol', 'Ürün İsmi': '50’lik Carlsberg Şişe', f'Fiyat ({bugun_tarih})': 98.00},
        {'Kategori': 'Alkol', 'Ürün İsmi': '50’lik Bud Şişe', f'Fiyat ({bugun_tarih})': 100.00},
        # İlaç (Manuel çünkü site post istiyor)
        {'Kategori': 'İlaç', 'Ürün İsmi': 'Aspirin', f'Fiyat ({bugun_tarih})': 100.43},
        {'Kategori': 'İlaç', 'Ürün İsmi': 'Mannitol', f'Fiyat ({bugun_tarih})': 102.38},
        {'Kategori': 'İlaç', 'Ürün İsmi': 'Plaquenil', f'Fiyat ({bugun_tarih})': 113.62},
        {'Kategori': 'İlaç', 'Ürün İsmi': 'Enfluvir', f'Fiyat ({bugun_tarih})': 326.90},
        # Araç
        {'Kategori': 'Araç', 'Ürün İsmi': 'Hyundai i20', f'Fiyat ({bugun_tarih})': 1256000.00},
        {'Kategori': 'Araç', 'Ürün İsmi': 'Renault Clio', f'Fiyat ({bugun_tarih})': 1536000.00},
        {'Kategori': 'Araç', 'Ürün İsmi': 'Toyota Corolla', f'Fiyat ({bugun_tarih})': 1953000.00},
        # Eğitim
        {'Kategori': 'Eğitim', 'Ürün İsmi': 'Anaokulu', f'Fiyat ({bugun_tarih})': 432000.00},
        {'Kategori': 'Eğitim', 'Ürün İsmi': 'İlkokul', f'Fiyat ({bugun_tarih})': 380800.00},
        {'Kategori': 'Eğitim', 'Ürün İsmi': 'Lise', f'Fiyat ({bugun_tarih})': 400700.00},
        # Yemek
        {'Kategori': 'Yemek', 'Ürün İsmi': 'Burger Menü', f'Fiyat ({bugun_tarih})': 400.00},
        {'Kategori': 'Yemek', 'Ürün İsmi': 'İskender', f'Fiyat ({bugun_tarih})': 325.00},
        {'Kategori': 'İçecek', 'Ürün İsmi': 'Coca-Cola', f'Fiyat ({bugun_tarih})': 50.00},
        # Diğer
        {'Kategori': 'Konut', 'Ürün İsmi': 'Elektrik (Mesken)', f'Fiyat ({bugun_tarih})': 2.07},
        {'Kategori': 'Konut', 'Ürün İsmi': 'Doğalgaz (Birim)', f'Fiyat ({bugun_tarih})': 9.88},
        {'Kategori': 'Saat', 'Ürün İsmi': 'Standart Saat', f'Fiyat ({bugun_tarih})': 1799.00},
        {'Kategori': 'Sinema', 'Ürün İsmi': 'Tam Bilet', f'Fiyat ({bugun_tarih})': 299.00},
        {'Kategori': 'Düğün', 'Ürün İsmi': 'Salon Kiralama', f'Fiyat ({bugun_tarih})': 75000.00},
    ]
    return pd.DataFrame(data)


# --- ANA AKIŞ ---

bugun_tarih = datetime.today().strftime('%Y-%m-%d')
st.info(f"📅 İşlem Tarihi: **{bugun_tarih}**")

if st.button("Taramayı Başlat (Tüm Liste)", type="primary"):

    products = get_product_list()
    successful_data = []

    # 1. PARALEL TARAMA (THREADING)
    st.write(f"🚀 **{len(products)}** adet tekli ürün paralel taranıyor...")

    with st.status("Hızlı Tarama Sürüyor...", expanded=True) as status:
        with concurrent.futures.ThreadPoolExecutor(max_workers=20) as executor:
            future_to_item = {executor.submit(scrape_single_product, item): item for item in products}

            completed = 0
            for future in concurrent.futures.as_completed(future_to_item):
                result = future.result()
                if result:
                    successful_data.append(result)

                completed += 1
                if completed % 10 == 0:
                    status.update(label=f"İlerliyor: {completed}/{len(products)} ürün tarandı...")

        status.update(label="Tekli ürünler bitti. Toplu listeler çekiliyor...", state="running")

        # 2. TOPLU LİSTELER (YAKIT, SU, VB.)
        df_bulk = fetch_bulk_data(bugun_tarih)

        # 3. MANUEL VERİLER
        df_manual = get_manual_data(bugun_tarih)

        status.update(label="Tamamlandı!", state="complete", expanded=False)

    # SONUÇ BİRLEŞTİRME
    df_single = pd.DataFrame(successful_data)

    # Sütun isimlerini standartlaştır
    if not df_single.empty:
        df_single.rename(columns={'Fiyat': f'Fiyat ({bugun_tarih})'}, inplace=True)

    df_final = pd.concat([df_single, df_bulk, df_manual], ignore_index=True)

    # "0" olan fiyatları en sona at (İsteğe bağlı)
    df_final = df_final.sort_values(by=f'Fiyat ({bugun_tarih})', ascending=False)

    st.success(f"Toplam {len(df_final)} satır veri başarıyla oluşturuldu.")

    tab1, tab2 = st.tabs(["📊 Veri Tablosu", "📈 Analiz"])
    with tab1:
        st.dataframe(df_final, use_container_width=True)
    with tab2:
        if not df_final.empty:
            st.bar_chart(df_final["Kategori"].value_counts())

    # Excel İndir
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine='xlsxwriter') as writer:
        df_final.to_excel(writer, index=False, sheet_name='TUFE_Sepeti')

    st.download_button(
        label="📥 Excel Olarak İndir",
        data=buffer.getvalue(),
        file_name=f"tufe_sepeti_{bugun_tarih}.xlsx",
        mime="application/vnd.ms-excel"
    )