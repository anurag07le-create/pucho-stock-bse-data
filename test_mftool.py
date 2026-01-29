from mftool import Mftool
obj = Mftool()

# Test getting valid schemes
try:
    print("Getting scheme codes...")
    codes = obj.get_scheme_codes()
    print(f"Found {len(codes)} schemes.")
    
    # Test a specific fund (e.g., axis bluechip - code might vary, picking one from documentation or search usually)
    # Using a common one or searching
    print("Searching for 'Axis Bluechip'...")
    schemes = obj.get_scheme_codes()
    axis_code = None
    for code, name in schemes.items():
        if "Axis Bluechip Fund - Direct Plan - Growth" in name:
            axis_code = code
            print(f"Found: {name} ({code})")
            break
            
    if axis_code:
        print(f"Getting NAV for {axis_code}...")
        quote = obj.get_scheme_quote(axis_code)
        print(quote)
    else:
        print("Could not find specific scheme to test NAV.")
        
except Exception as e:
    print(f"Error: {e}")
