import json
import csv
import sys

def json_to_csv(json_file_path, csv_file_path):
    print(f"Reading from {json_file_path}...")
    try:
        with open(json_file_path, 'r') as f:
            data = json.load(f)
    except FileNotFoundError:
        print(f"Error: Could not find {json_file_path}")
        return
    except json.JSONDecodeError:
        print(f"Error: Invalid JSON format in {json_file_path}")
        return

    # Define the exact hierarchy and mapping to match the requested CSV rows
    # Format: (Section, Display Name, [JSON Path in structured data])
    rows_mapping = [
        ("Lease Summary Of Material Terms", "", []), # Title row
        ("PARTIES & PREMISES", "", []),
        ("", "Address", ["parties_and_premises", "address"]),
        ("", "Unit", ["parties_and_premises", "unit"]),
        ("", "Landlord", ["parties_and_premises", "landlord"]),
        ("", "Tenant", ["parties_and_premises", "tenant"]),
        ("", "DBA Name", ["parties_and_premises", "dba_name"]),
        ("", "Leased Area (SF)", ["parties_and_premises", "leased_area_sf"]),
        ("", "Remeasurement Provision", ["parties_and_premises", "remeasurement_provision"]),
        ("", "Security Deposit ($)", ["parties_and_premises", "security_deposit"]),
        ("", "Guarantor", ["parties_and_premises", "guarantor"]),
        
        ("KEY DATES", "", []),
        ("", "Lease Term (Months)", ["key_dates", "lease_term_months"]),
        ("", "Lease Term Notes", ["key_dates", "lease_term_notes"]),
        ("", "Free Rent ($/Months)", ["key_dates", "free_rent_months"]),
        ("", "Tenant Allowance ($)", ["key_dates", "tenant_allowance"]),
        ("", "Deadline to Submit Plans", ["key_dates", "deadline_to_submit_plans"]),
        ("", "Deadline to Apply for Permits", ["key_dates", "deadline_to_apply_permits"]),
        ("", "Tenant Possession Date", ["key_dates", "tenant_possession_date"]),
        ("", "Possession before permits (Y/N)", ["key_dates", "possession_before_permits"]),
        ("", "Landlord Delivery Date", ["key_dates", "landlord_delivery_date"]),
        ("", "Rent Commencement Date", ["key_dates", "rent_commencement_date"]),
        
        ("OPTIONS", "", []),
        ("Renewal Options", "", []),
        ("", "Number of Options", ["options", "renewal_options", "number_of_options"]),
        ("", "Term (Years)", ["options", "renewal_options", "term_years"]),
        ("", "Type", ["options", "renewal_options", "type"]),
        ("", "Earliest Notice", ["options", "renewal_options", "earliest_notice"]),
        ("", "Latest Notice", ["options", "renewal_options", "latest_notice"]),
        ("", "Tenant Initiates (Y/N)", ["options", "renewal_options", "tenant_initiates"]),
        ("", "Notes", ["options", "renewal_options", "notes"]),
        
        ("Early Termination Rights", "", []),
        ("", "Description", ["options", "early_termination", "description"]),
        ("", "Sales Kickout", ["options", "early_termination", "sales_kickout"]),
        ("", "Co-Tenancy", ["options", "early_termination", "co_tenancy"]),
        
        ("Other Options", "", []),
        ("", "Contraction Option (Y/N)", ["options", "other_options", "contraction_option"]),
        ("", "Expansion Option (Y/N)", ["options", "other_options", "expansion_option"]),
        ("", "Purchase Option (Y/N)", ["options", "other_options", "purchase_option"]),
        
        ("SUBLEASE & ASSIGNMENT", "", []),
        ("", "Written Notice (Y/N)", ["sublease_and_assignment", "written_notice"]),
        ("", "LL Consent Terms", ["sublease_and_assignment", "ll_consent_terms"]),
        ("", "Rent Profits %", ["sublease_and_assignment", "rent_profits_pct"]),
        ("", "3rd Party (Y/N)", ["sublease_and_assignment", "third_party"]),
        ("", "Affiliates (Y/N)", ["sublease_and_assignment", "affiliates"]),
        ("", "Change of Control (Y/N)", ["sublease_and_assignment", "change_of_control"]),
        ("", "Recapture of Space (Y/N)", ["sublease_and_assignment", "recapture_of_space"]),
        ("", "Processing Fee", ["sublease_and_assignment", "processing_fee"]),
        ("", "Other", ["sublease_and_assignment", "other"]),
        ("", "Notes", ["sublease_and_assignment", "notes"]),
        
        ("TENANT INSURANCE", "", []),
        ("", "General Liability", ["tenant_insurance", "general_liability"]),
        ("", "Property", ["tenant_insurance", "property"]),
        ("", "Workers Comp", ["tenant_insurance", "workers_comp"]),
        ("", "Auto", ["tenant_insurance", "auto"]),
        ("", "Business Interruption", ["tenant_insurance", "business_interruption"]),
        ("", "Employer Liability", ["tenant_insurance", "employer_liability"]),
        
        ("SIGNAGE RIGHTS & PERMITTED USE", "", []),
        ("", "Design Standards Attached (Y/N)", ["signage_and_permitted_use", "design_standards_attached"]),
        ("", "Approval", ["signage_and_permitted_use", "approval"]),
        ("", "Description & Types", ["signage_and_permitted_use", "description_and_types"]),
        ("", "Removal/Repair/Replacement", ["signage_and_permitted_use", "removal_repair_replacement"]),
        ("", "Permitted Use / Exclusive Use", ["signage_and_permitted_use", "permitted_use_exclusive_use"]),
        ("", "Radius Restriction for Exclusive Use", ["signage_and_permitted_use", "radius_restriction_exclusive"]),
        
        ("RENT", "", []),
        ("Minimum Base Rent", "", []),
        ("", "Annual ($)", ["rent", "minimum_base_rent", "annual"]),
        ("", "Monthly ($)", ["rent", "minimum_base_rent", "monthly"]),
        ("", "Annual ($/psf)", ["rent", "minimum_base_rent", "annual_psf"]),
        
        ("", "Percentage Rent Details", ["rent", "percentage_rent_details"]),
        ("", "Late Fee Calculation Method", ["rent", "late_fee_method"]),
        ("", "Late Fee %", ["rent", "late_fee_pct"]),  # Notice schema just uses late_fee_pct
        ("", "Grace Period", ["rent", "grace_period"]),
        ("", "Notes", ["rent", "notes"]),
        ("", "Holdover Permitted (Y/N)", ["rent", "holdover_permitted"]),
        ("", "Holdover Fee (%/$)", ["rent", "holdover_fee"]),
        ("", "Holdover Damages", ["rent", "holdover_damages"]),
        ("", "Total Rent", ["rent", "total_rent_table"]), # Need special handling here if it's an array
        
        ("CAM", "", []),
        ("", "Pro Rata Share", ["cam", "pro_rata_share"]),
        ("", "Cap", ["cam", "cap"]),
        ("", "Cap Type", ["cam", "cap_type"]),
        ("", "Expense Stop", ["cam", "expense_stop"]),
        ("", "Denominator Definition", ["cam", "denominator_definition"]),
        ("", "Base Year", ["cam", "base_year"]),
        ("", "Admin Fee", ["cam", "admin_fee"]),
        ("", "Admin Exclusions", ["cam", "admin_exclusions"]),
        ("", "Gross Up Provision", ["cam", "gross_up_provision"]),
        ("", "Reconciliation", ["cam", "reconciliation"]),
        ("", "Payment Frequency", ["cam", "payment_frequency"]),
        ("", "Audit Rights", ["cam", "audit_rights"]),
        ("", "Inclusions", ["cam", "inclusions"]),
        ("", "Exclusions", ["cam", "exclusions"]),
        ("", "Notes", ["cam", "notes"]),
        
        ("TAXES", "", []),
        ("", "Incl in Operating (Y/N)", ["taxes", "included_in_operating"]),
        ("", "Pro Rata Share %", ["taxes", "pro_rata_share_pct"]),
        ("", "Payment Frequency", ["taxes", "payment_frequency"]),
        ("", "Audit Rights", ["taxes", "audit_rights"]),
        ("", "Denominator Definition (Y/N)", ["taxes", "denominator_definition"]),
        ("", "Right To Contest", ["taxes", "right_to_contest"]),
        ("", "Base Year (Y/N)", ["taxes", "base_year"]),
        ("", "Paid to Tax Authority (Y/N)", ["taxes", "paid_to_tax_authority"]),
        ("", "1st Year Estimate", ["taxes", "first_year_estimate"]),
        
        ("DEFAULT", "", []),
        ("", "Monetary Notice & Cure", ["default", "monetary_notice_and_cure"]),
        ("", "Non Monetary Notice & Cure", ["default", "non_monetary_notice_and_cure"]),
        ("", "Notes", ["default", "notes"]),
        
        ("SPECIAL COMPLIANCE PROVISIONS", "", []),
        ("", "Statement", ["special_compliance_provisions", "statement"]),
    ]

    print(f"Writing CSV output to {csv_file_path}...")
    with open(csv_file_path, 'w', newline='') as csvfile:
        writer = csv.writer(csvfile)
        
        # Header Row
        writer.writerow(["Field Name", "Result", "Confidence", "Source/Note"])
        
        for section, display_name, path in rows_mapping:
            # Row purely for Section Header
            if not display_name and not path:
                writer.writerow([section, "", "", ""])
                continue
                
            # Row for Section sub-header (e.g. Renewal Options)
            if display_name and not path:
                writer.writerow(["  " + display_name, "", "", ""])
                continue

            # Row for actual data fields
            val_obj = data
            found = True
            for key in path:
                if isinstance(val_obj, dict) and key in val_obj:
                    val_obj = val_obj[key]
                else:
                    found = False
                    break
            
            # Print value depending if it was found
            row_name = (section if section else display_name)
            
            # Indent field names for better CSV readability
            if not section:
                row_name = "  " + row_name

            if found and isinstance(val_obj, dict) and 'value' in val_obj:
                 result = val_obj.get('value')
                 confidence = val_obj.get('confidence', '')
                 
                 source = val_obj.get('source', '')
                 note = val_obj.get('note', '')
                 
                 # Format boolean values
                 if isinstance(result, bool):
                     result = "Y" if result else "N"
                 elif result is None or str(result).lower() == 'null':
                     result = "N/A"
                     
                 # Clean up source/note 
                 extra_info = []
                 if source and str(source).lower() not in ["null", "not found", "none"]:
                     extra_info.append(f"Source: {source}")
                 if note and str(note).lower() not in ["null", "not found", "none", "no document provided", "no document provided for extraction.", "no document attached."]:
                     extra_info.append(f"Note: {note}")
                 
                 writer.writerow([row_name, result, confidence, " | ".join(extra_info)])
            
            elif found and isinstance(val_obj, list):
                # Handle array fields (like Total rent table)
                if not val_obj:
                    writer.writerow([row_name, "Array (0 items)", "", ""])
                else:
                    lines = []
                    for item in val_obj:
                        if isinstance(item, dict):
                            # format keys and values
                            parts = [f"{k}: {v}" for k, v in item.items() if k != 'source' and k != 'note']
                            lines.append(" | ".join(parts))
                        else:
                            lines.append(str(item))
                    
                    # Also try to grab a source if the first item has one
                    source_str = ""
                    if isinstance(val_obj[0], dict) and 'source' in val_obj[0]:
                        source_str = f"Source: {val_obj[0]['source']}"
                        
                    writer.writerow([row_name, "\n".join(lines), "", source_str])
            else:
                 writer.writerow([row_name, "N/A", "", "Field missing from JSON"])

    print("Success!")

if __name__ == "__main__":
    json_to_csv("extracted_lease_data.json", "lease_summary.csv")
