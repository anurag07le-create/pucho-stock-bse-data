from bsedata.bse import BSE

b = BSE()
print(b)
try:
    # Reliance Industries stock code is 500325
    quote = b.getQuote('538734')
    print(quote)
except Exception as e:
    print(f"Error: {e}")
