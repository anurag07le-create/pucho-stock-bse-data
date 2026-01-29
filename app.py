from flask import Flask, jsonify, render_template, request
import yfinance as yf
import datetime
import os
import tempfile
import traceback

app = Flask(__name__)

# Lazy loading globals
b = None
obj = None

def get_writable_dir():
    return tempfile.gettempdir()

def get_bse_instance():
    global b
    if b is None:
        try:
            # Import here to prevent top-level crash
            from bsedata.bse import BSE
            b = BSE()
            # Removed updateScripCodes()
        except Exception as e:
            print(f"BSE Setup failed: {e}")
            traceback.print_exc()
    return b

def get_mftool_instance():
    global obj
    if obj is None:
        try:
            # Import here
            from mftool import Mftool
            cwd = os.getcwd()
            try:
                os.chdir(get_writable_dir())
                obj = Mftool()
            except Exception as e:
                print(f"Mftool init error: {e}")
                traceback.print_exc()
            finally:
                os.chdir(cwd)
        except Exception as e:
             print(f"Mftool Setup failed: {e}")
             traceback.print_exc()
    return obj

@app.route('/health')
def health():
    return jsonify({"status": "ok", "time": datetime.datetime.now().isoformat()})

@app.route('/health')
def health():
    return jsonify({"status": "ok", "time": datetime.datetime.now().isoformat()})

def get_bse_data(symbol):
    try:
        # bsedata works best with Scrip Codes (numeric)
        # If the bsedata update fails or returns useless data, we will catch it.
        # Note: b.updateScripCodes() might be needed once, but it's heavy. 
        # We'll skip it for speed unless necessary for mapping, relying on direct code queries if provided.
        
        b_inst = get_bse_instance()
        if not b_inst:
             return None

        q = b_inst.getQuote(symbol)
        if not q or 'currentValue' not in q:
            return None
            
        return {
            "symbol": q.get('scripCode', symbol),
            "name": q.get('companyName', symbol),
            "price": q.get('currentValue'),
            "updatedOn": q.get('updatedOn'),
            "change": q.get('pChange'), # percent change
            "source": "bsedata"
        }
    except Exception as e:
        print(f"bsedata error: {e}")
        return None

def get_yfinance_data(symbol):
    try:
        # Append .BO for BSE if not present
        ticker_symbol = symbol if symbol.endswith('.BO') else f"{symbol}.BO"
        ticker = yf.Ticker(ticker_symbol)
        data = ticker.fast_info
        
        # fallback to history if fast_info missing (sometimes happens)
        last_price = data.last_price
        if not last_price:
             hist = ticker.history(period="1d")
             if not hist.empty:
                 last_price = hist['Close'].iloc[-1]
             else:
                 return None

        # Try to get more info
        info = ticker.info
        name = info.get('longName', symbol)
        
        # Calculate change if possible, else 0
        prev_close = data.previous_close
        change_p = ((last_price - prev_close) / prev_close) * 100 if prev_close else 0.0

        return {
            "symbol": symbol.upper(),
            "name": name,
            "price": f"{last_price:,.2f}",
            "updatedOn": datetime.datetime.now().strftime("%d %b %Y %H:%M"),
            "change": f"{change_p:.2f}",
            "source": "yfinance"
        }
    except Exception as e:
        print(f"yfinance error: {e}")
        return None

# from mftool import Mftool # Moved to inside function

# obj = Mftool() # Handled by get_mftool_instance

def get_mf_data(query):
    try:
        scheme_code = None
        obj_inst = get_mftool_instance()
        if not obj_inst:
            return None
        
        # If query is a code (numeric)
        if query.isdigit():
            scheme_code = query
        else:
            # Search by name
            # mftool's get_scheme_codes() returns a dict {code: name}
            # We filter this dict. This might be slow if done on every request, 
            # but mftool caches it internally in the object usually.
            schemes = obj_inst.get_scheme_codes()
            query_lower = query.lower()
            for code, name in schemes.items():
                if query_lower in name.lower():
                    scheme_code = code
                    break
        
        if not scheme_code:
            return None

        # Fetch details
        # get_scheme_quote returns: {'fund_house': '...', 'scheme_type': '...', 'scheme_category': '...', 'scheme_code': '...', 'scheme_name': '...', 'scheme_start_date': 'dict', 'scheme_nav': '...', 'scheme_info': '...'}
        quote = obj_inst.get_scheme_quote(scheme_code)
        
        if not quote:
            return None

        return {
            "symbol": quote.get('scheme_code'),
            "name": quote.get('scheme_name'),
            "price": quote.get('nav'), # MF price is NAV
            "updatedOn": quote.get('last_updated', datetime.datetime.now().strftime("%d-%b-%Y")),
            "change": "0.00", # MF API often doesn't give instant change % in simple quote, defaulting to 0 or could calculate if history fetched
            "source": "mftool (NAV)"
        }
    except Exception as e:
        print(f"mftool error: {e}")
        return None

@app.route('/')
def home():
    return render_template('index.html')

@app.route('/api/stock/<symbol>')
def stock_price(symbol):
    data = None
    
    # Logic: 
    # 1. If numeric, try bsedata first, then yfinance (as 123456.BO)
    # 2. If text (e.g. MRF), try yfinance first (as MRF.BO). bsedata doesn't support tickers easily without mapping.
    
    if symbol.isdigit():
        data = get_bse_data(symbol)
        if not data:
            data = get_yfinance_data(symbol)
    else:
        # Convert user friendly symbol to likely BSE ticker
        # User said "MRF" -> "MRF.BO"
        # "JIOFIN" -> "JIOFIN.BO"
        data = get_yfinance_data(symbol)

    if data:
        return jsonify(data)
    else:
        return jsonify({"error": "Stock not found or data unavailable"}), 404

@app.route('/api/mf/<query>')
def mf_price(query):
    data = get_mf_data(query)
    if data:
        return jsonify(data)
    else:
        return jsonify({"error": "Mutual Fund not found"}), 404

@app.route('/api/mf/search/<query>')
def mf_search(query):
    try:
        if not query:
             return jsonify([])
             
        obj_inst = get_mftool_instance()
        if not obj_inst:
             return jsonify({"error": "MF Tool failed to init"}), 500

        schemes = obj_inst.get_scheme_codes() # dict: code -> name
        results = []
        query_lower = query.lower()
        
        # Limit results to 20 to avoid payload explosion
        count = 0
        for code, name in schemes.items():
            if query_lower in name.lower():
                results.append({"code": code, "name": name})
                count += 1
                if count >= 30:
                    break
                    
        return jsonify(results)
    except Exception as e:
        print(f"Search error: {e}")
        return jsonify({"error": str(e)}), 500

if __name__ == '__main__':
    port = int(os.environ.get("PORT", 5000))
    app.run(host='0.0.0.0', port=port, debug=False)
