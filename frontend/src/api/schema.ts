// Generated from velora.api.app.openapi(). Run pnpm api:generate.
export interface paths {
    "/health": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Health */
        get: operations["health_health_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/workspace/session": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Workspace Session */
        get: operations["workspace_session_workspace_session_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/workspace/counts": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Workspace Counts */
        get: operations["workspace_counts_workspace_counts_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/workspace/clients": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Workspace Clients */
        get: operations["list_workspace_clients_workspace_clients_get"];
        put?: never;
        /** Create Workspace Client */
        post: operations["create_workspace_client_workspace_clients_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/workspace/clients/search": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Search Workspace Clients */
        post: operations["search_workspace_clients_workspace_clients_search_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/workspace/clients/{client_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Workspace Client */
        get: operations["get_workspace_client_workspace_clients__client_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/workspace/cases": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Workspace Cases */
        get: operations["list_workspace_cases_workspace_cases_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/workspace/cases/{case_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Workspace Case */
        get: operations["get_workspace_case_workspace_cases__case_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/workspace/activity": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Workspace Activity */
        get: operations["workspace_activity_workspace_activity_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Create Case */
        post: operations["create_case_cases_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Case */
        get: operations["get_case_cases__case_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/profile": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /** Update Profile */
        patch: operations["update_profile_cases__case_id__profile_patch"];
        trace?: never;
    };
    "/workspace/cases/{case_id}/profile": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /** Update Workspace Profile */
        patch: operations["update_workspace_profile_workspace_cases__case_id__profile_patch"];
        trace?: never;
    };
    "/cases/{case_id}/documents/batch": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Upload Batch */
        post: operations["upload_batch_cases__case_id__documents_batch_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/documents": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Documents */
        get: operations["list_documents_cases__case_id__documents_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/documents/{document_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Document */
        get: operations["get_document_cases__case_id__documents__document_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/documents/{document_id}/file": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get File */
        get: operations["get_file_cases__case_id__documents__document_id__file_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/documents/{document_id}/review": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Review Document */
        post: operations["review_document_cases__case_id__documents__document_id__review_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/documents/{document_id}/fields": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /** Review Fields */
        patch: operations["review_fields_cases__case_id__documents__document_id__fields_patch"];
        trace?: never;
    };
    "/cases/{case_id}/documents/{document_id}/ocr/retry": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Retry Ocr */
        post: operations["retry_ocr_cases__case_id__documents__document_id__ocr_retry_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/readiness": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Readiness */
        get: operations["get_readiness_cases__case_id__readiness_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/notifications": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Notifications */
        get: operations["get_notifications_cases__case_id__notifications_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/notifications/{notification_id}/acknowledge": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Acknowledge */
        post: operations["acknowledge_cases__case_id__notifications__notification_id__acknowledge_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/audit": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Audit */
        get: operations["get_audit_cases__case_id__audit_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/financial-profile": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Financial Profile */
        get: operations["get_financial_profile_cases__case_id__financial_profile_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/reconciliation/run": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Run Reconciliation */
        post: operations["run_reconciliation_cases__case_id__reconciliation_run_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/reconciliation": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Reconciliation */
        get: operations["get_reconciliation_cases__case_id__reconciliation_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/reconciliation/{conflict_id}/resolve": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Resolve Conflict */
        post: operations["resolve_conflict_cases__case_id__reconciliation__conflict_id__resolve_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/tax/eligibility": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Tax Eligibility */
        get: operations["get_tax_eligibility_cases__case_id__tax_eligibility_get"];
        put?: never;
        /** Evaluate Tax Eligibility */
        post: operations["evaluate_tax_eligibility_cases__case_id__tax_eligibility_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/tax/readiness": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Tax Readiness */
        get: operations["get_tax_readiness_cases__case_id__tax_readiness_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/tax/declarations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Tax Declarations */
        get: operations["list_tax_declarations_cases__case_id__tax_declarations_get"];
        /** Record Tax Declaration */
        put: operations["record_tax_declaration_cases__case_id__tax_declarations_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/tax/regimes": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Compare Tax Regimes */
        get: operations["compare_tax_regimes_cases__case_id__tax_regimes_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/tax/computations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Tax Computations */
        get: operations["list_tax_computations_cases__case_id__tax_computations_get"];
        put?: never;
        /** Create Tax Computation */
        post: operations["create_tax_computation_cases__case_id__tax_computations_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/tax/computations/{computation_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Tax Computation */
        get: operations["get_tax_computation_cases__case_id__tax_computations__computation_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/tax/computations/{computation_id}/review": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Review Tax Computation */
        post: operations["review_tax_computation_cases__case_id__tax_computations__computation_id__review_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/return/readiness": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Return Readiness */
        get: operations["get_return_readiness_cases__case_id__return_readiness_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/return/declarations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Return Declarations */
        get: operations["list_return_declarations_cases__case_id__return_declarations_get"];
        /** Save Return Declaration */
        put: operations["save_return_declaration_cases__case_id__return_declarations_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/return/credit-events": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Return Credit Events */
        get: operations["list_return_credit_events_cases__case_id__return_credit_events_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/return/drafts": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Return Drafts */
        get: operations["list_return_drafts_cases__case_id__return_drafts_get"];
        put?: never;
        /** Create Return Draft */
        post: operations["create_return_draft_cases__case_id__return_drafts_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/return/drafts/{draft_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Return Draft */
        get: operations["get_return_draft_cases__case_id__return_drafts__draft_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/return/drafts/{draft_id}/validation": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Validate Return Draft */
        get: operations["validate_return_draft_cases__case_id__return_drafts__draft_id__validation_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/return/drafts/{draft_id}/fields/{field_key}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Return Field */
        get: operations["get_return_field_cases__case_id__return_drafts__draft_id__fields__field_key__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/return/drafts/{draft_id}/evidence": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Return Evidence */
        get: operations["get_return_evidence_cases__case_id__return_drafts__draft_id__evidence_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/return/drafts/{draft_id}/reviews": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Return Reviews */
        get: operations["list_return_reviews_cases__case_id__return_drafts__draft_id__reviews_get"];
        put?: never;
        /** Save Return Review */
        post: operations["save_return_review_cases__case_id__return_drafts__draft_id__reviews_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/return/drafts/{draft_id}/summary": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Return Summary */
        get: operations["get_return_summary_cases__case_id__return_drafts__draft_id__summary_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/return/drafts/{draft_id}/report": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Download Return Report */
        get: operations["download_return_report_cases__case_id__return_drafts__draft_id__report_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/return/drafts/{draft_id}/export-capabilities": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Return Export Capabilities */
        get: operations["get_return_export_capabilities_cases__case_id__return_drafts__draft_id__export_capabilities_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/return/drafts/{draft_id}/export": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Export Return */
        get: operations["export_return_cases__case_id__return_drafts__draft_id__export_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/return/drafts/{draft_id}/official": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Official Evaluation */
        get: operations["get_official_evaluation_cases__case_id__return_drafts__draft_id__official_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/return/drafts/{draft_id}/official/candidate": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Download Official Candidate */
        get: operations["download_official_candidate_cases__case_id__return_drafts__draft_id__official_candidate_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/return/drafts/{draft_id}/official/taxpayer-confirmation": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Get Taxpayer Confirmation */
        get: operations["get_taxpayer_confirmation_cases__case_id__return_drafts__draft_id__official_taxpayer_confirmation_get"];
        put?: never;
        /** Confirm Official Representation */
        post: operations["confirm_official_representation_cases__case_id__return_drafts__draft_id__official_taxpayer_confirmation_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/return/drafts/{draft_id}/official/exports": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** List Official Exports */
        get: operations["list_official_exports_cases__case_id__return_drafts__draft_id__official_exports_get"];
        put?: never;
        /** Create Official Export */
        post: operations["create_official_export_cases__case_id__return_drafts__draft_id__official_exports_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/return/drafts/{draft_id}/official/exports/{export_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Download Official Export */
        get: operations["download_official_export_cases__case_id__return_drafts__draft_id__official_exports__export_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/knowledge/index": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Index Knowledge */
        post: operations["index_knowledge_cases__case_id__knowledge_index_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/knowledge/search": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Search Knowledge */
        post: operations["search_knowledge_cases__case_id__knowledge_search_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/cases/{case_id}/assistant/query": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Query Assistant */
        post: operations["query_assistant_cases__case_id__assistant_query_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /** ActivityItem */
        ActivityItem: {
            /** Id */
            id: string;
            /** Case Id */
            case_id: string;
            /** Client Name */
            client_name: string;
            /** Event */
            event: string;
            /** Message */
            message: string | null;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Acknowledged */
            acknowledged: boolean | null;
        };
        /** AssistantQuery */
        AssistantQuery: {
            /** Question */
            question: string;
            /**
             * Space
             * @default CASE
             * @enum {string}
             */
            space: "CASE" | "OFFICIAL";
        };
        /** AssistantReply */
        AssistantReply: {
            /** Status */
            status: string;
            /** Answer */
            answer: string;
            /** Method */
            method: string;
            /** Citations */
            citations: {
                [key: string]: unknown;
            }[];
        };
        /** BusinessElection */
        BusinessElection: {
            /**
             * Prior State
             * @enum {string}
             */
            prior_state: "DEFAULT_NEW" | "CONTINUING_OLD" | "WITHDRAWN_TO_NEW";
            /**
             * Action
             * @enum {string}
             */
            action: "NONE" | "OPT_OUT_OF_NEW" | "WITHDRAW_OLD";
            /** Filed On */
            filed_on?: string | null;
            /** Sources */
            sources?: components["schemas"]["Source"][];
        };
        /** BusinessSchedule */
        BusinessSchedule: {
            /** Activity Code */
            activity_code: string;
            /** Activity Name */
            activity_name: string;
            /** Trade Name */
            trade_name: string;
            /** Creditors */
            creditors: string;
            /** Inventory */
            inventory: string;
            /** Debtors */
            debtors: string;
            /** Cash In Hand */
            cash_in_hand: string;
            /** Profit At 6 Percent */
            profit_at_6_percent?: string | null;
            /** Profit At 8 Percent */
            profit_at_8_percent?: string | null;
        };
        /** CaseCreate */
        CaseCreate: {
            /** Salary */
            salary?: boolean | null;
            /** Interest */
            interest?: boolean | null;
            /** Tax Credits */
            tax_credits?: boolean | null;
            /** Business */
            business?: boolean | null;
            /** Resident Individual */
            resident_individual?: boolean | null;
            /** Unsupported Income */
            unsupported_income?: boolean | null;
            /** Presumptive Eligible */
            presumptive_eligible?: boolean | null;
            /** Taxpayer Pan */
            taxpayer_pan?: string | null;
            /** Client Id */
            client_id: string;
            /**
             * Target Form
             * @enum {string}
             */
            target_form: "ITR-1" | "ITR-4";
            /**
             * Assessment Year
             * @default 2026-27
             */
            assessment_year: string;
        };
        /** CaseDetail */
        CaseDetail: {
            /** Id */
            id: string;
            /** Client Id */
            client_id: string;
            /** Client Name */
            client_name: string;
            /** Assessment Year */
            assessment_year: string;
            /**
             * Target Form
             * @enum {string}
             */
            target_form: "ITR-1" | "ITR-4";
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Stage
             * @enum {string}
             */
            stage: "COLLECT_DOCUMENTS" | "VERIFY_EVIDENCE" | "RECONCILE_CONFLICTS" | "REVIEW_COMPUTATION" | "REVIEW_RETURN" | "INTERNAL_FINALIZED" | "STALE" | "NEEDS_INFORMATION" | "READY_FOR_CA";
            /** Document Count */
            document_count: number;
            /** Pending Documents */
            pending_documents: number;
            /** Conflict Count */
            conflict_count: number;
            /** Evidence Status */
            evidence_status: string;
            /** Reconciliation Status */
            reconciliation_status: string;
            /** Computation Status */
            computation_status: string | null;
            /** Return Status */
            return_status: string;
            /** Draft Id */
            draft_id: string | null;
            /** Stale */
            stale: boolean;
            /** Finding Count */
            finding_count: number;
            /** Profile Revision */
            profile_revision: number;
            profile: components["schemas"]["SafeProfile"];
            /** Checklist */
            checklist: components["schemas"]["ChecklistEntry"][];
            /** Findings */
            findings: components["schemas"]["Finding"][];
        };
        /** CaseView */
        CaseView: {
            /** Id */
            id: string;
            /** Client Id */
            client_id: string;
            /** Ca Id */
            ca_id: string;
            /** Assessment Year */
            assessment_year: string;
            /**
             * Target Form
             * @enum {string}
             */
            target_form: "ITR-1" | "ITR-4";
            profile: components["schemas"]["ProfileFacts"];
            /** Profile Revision */
            profile_revision: number;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /** ChecklistEntry */
        ChecklistEntry: {
            /** Key */
            key: string;
            /** Label */
            label: string;
            /** Status */
            status: string;
        };
        /** ClientCreate */
        ClientCreate: {
            /** Display Name */
            display_name: string;
            /** Principal Id */
            principal_id?: string | null;
        };
        /** ClientSearch */
        ClientSearch: {
            /** Name Or Reference */
            name_or_reference: string;
        };
        /** ClientSummary */
        ClientSummary: {
            /** Id */
            id: string;
            /** Display Name */
            display_name: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Case Count */
            case_count: number;
            /** Document Count */
            document_count: number;
            /**
             * Access
             * @enum {string}
             */
            access: "CA_ONLY" | "LOCAL_CLIENT";
        };
        /** ComputationReview */
        ComputationReview: {
            /**
             * Decision
             * @enum {string}
             */
            decision: "APPROVE" | "REJECT";
            /** Reason */
            reason: string;
        };
        /** ConflictResolution */
        ConflictResolution: {
            /** Expected Version */
            expected_version: number;
            /**
             * Action
             * @enum {string}
             */
            action: "SELECT_OBSERVATION" | "CORRECT_AMOUNT";
            /**
             * Observation Id
             * Format: uuid
             */
            observation_id: string;
            /** Amount */
            amount?: string | null;
            /** Reason */
            reason: string;
        };
        /** CreditDisclosure */
        CreditDisclosure: {
            /**
             * Group Id
             * Format: uuid
             */
            group_id: string;
            /**
             * Schedule
             * @enum {string}
             */
            schedule: "SALARY_TDS" | "OTHER_TDS" | "TCS" | "PAYMENT";
            /** Name */
            name?: string | null;
            /** Income Offered */
            income_offered?: string | null;
            /** Income Head */
            income_head?: ("SALARY" | "OTHER_SOURCES" | "BUSINESS") | null;
            /** Tds Section */
            tds_section?: string | null;
            /** Withholding Base */
            withholding_base?: string | null;
            /** Bsr Code */
            bsr_code?: string | null;
            /** Challan Serial */
            challan_serial?: string | null;
        };
        /** DeclarationWrite */
        DeclarationWrite: {
            /** Expected Version */
            expected_version: number;
            declarations: components["schemas"]["Declarations"];
            /** Basis */
            basis: string;
            /** Sources */
            sources?: components["schemas"]["Source"][];
        };
        /** Declarations */
        Declarations: {
            /** Taxpayer Type */
            taxpayer_type?: ("INDIVIDUAL" | "HUF" | "RESIDENT_NON_LLP_FIRM" | "OTHER") | null;
            /** Residence */
            residence?: ("ROR" | "RNOR" | "NON_RESIDENT") | null;
            /** Age */
            age?: ("UNDER_60" | "60_TO_79" | "80_PLUS") | null;
            /** Salary */
            salary?: boolean | null;
            /** Interest */
            interest?: boolean | null;
            /** Ordinary Salary Pension Only */
            ordinary_salary_pension_only?: boolean | null;
            /** Ordinary Bank Interest Only */
            ordinary_bank_interest_only?: boolean | null;
            /** Business */
            business?: ("NONE" | "44AD" | "44ADA" | "44AE" | "OTHER") | null;
            /** House Properties */
            house_properties?: number | null;
            /** Capital Gains */
            capital_gains?: ("NONE" | "112A_ONLY" | "OTHER") | null;
            /** Section 112A Gain */
            section_112a_gain?: string | null;
            /** Form Total Income Excluding 112A */
            form_total_income_excluding_112a?: string | null;
            /** Agricultural Income */
            agricultural_income?: string | null;
            /** Foreign Income Assets Or Signing Authority */
            foreign_income_assets_or_signing_authority?: boolean | null;
            /** Carried Or Carryforward Loss */
            carried_or_carryforward_loss?: boolean | null;
            /** Company Director */
            company_director?: boolean | null;
            /** Unlisted Equity */
            unlisted_equity?: boolean | null;
            /** Section 194N */
            section_194n?: boolean | null;
            /** Deferred Esop */
            deferred_esop?: boolean | null;
            /** Special Rate Or Prohibited Income */
            special_rate_or_prohibited_income?: boolean | null;
            /** Other Form Exclusion */
            other_form_exclusion?: boolean | null;
            /** Other Ordinary Income */
            other_ordinary_income?: boolean | null;
            /** Additional Exemptions Or Deductions */
            additional_exemptions_or_deductions?: boolean | null;
            /** Deductions */
            deductions?: components["schemas"]["Deduction"][] | null;
            /** Regime */
            regime?: ("NEW" | "OLD") | null;
            /** Old Regime Option */
            old_regime_option?: ("AVAILABLE" | "UNAVAILABLE") | null;
            /** Filing Due Date */
            filing_due_date?: string | null;
            /** Filing Date */
            filing_date?: string | null;
            /** Required To File */
            required_to_file?: boolean | null;
            /** Credit Status */
            credit_status?: {
                [key: string]: "NONE" | "RECONCILED";
            };
            /** Ordinary Interest Rules Apply */
            ordinary_interest_rules_apply?: boolean | null;
            presumptive?: components["schemas"]["PresumptiveDeclaration"] | null;
            business_election?: components["schemas"]["BusinessElection"] | null;
        };
        /** Deduction */
        Deduction: {
            /**
             * Section
             * @enum {string}
             */
            section: "80C" | "80TTA" | "80TTB";
            /** Eligible Amount */
            eligible_amount: string;
            /** Sources */
            sources: components["schemas"]["Source"][];
        };
        /** DeductionInstrument */
        DeductionInstrument: {
            /** Identification Number */
            identification_number: string;
            /** Amount */
            amount: string;
            source: components["schemas"]["Source"];
        };
        /** DocumentSummary */
        DocumentSummary: {
            /** Id */
            id: string;
            /** Original Name */
            original_name: string;
            /** Kind */
            kind: string;
            /** Assessment Year */
            assessment_year: string | null;
            /** Status */
            status: string;
            /** Processing Status */
            processing_status: string;
            /** Ocr Status */
            ocr_status: string;
            /** Issue Codes */
            issue_codes: string[];
            /** Size Bytes */
            size_bytes: number;
            /** Revision */
            revision: number;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
        };
        /** DraftDecision */
        DraftDecision: {
            /** Expected Review Version */
            expected_review_version: number;
            /**
             * Action
             * @enum {string}
             */
            action: "COMMENT" | "CONFIRM_FIELD" | "REQUEST_CORRECTION" | "ACKNOWLEDGE_FINDING" | "APPROVE" | "FINALIZE";
            /** Reason */
            reason: string;
            /** Field */
            field?: string | null;
            /** Finding Id */
            finding_id?: string | null;
            /** Recipient */
            recipient?: ("CA" | "CLIENT") | null;
        };
        /** DraftHistory */
        DraftHistory: {
            /** Items */
            items: components["schemas"]["DraftSummary"][];
            /** Next Offset */
            next_offset: number | null;
        };
        /** DraftSummary */
        DraftSummary: {
            /** Id */
            id: string;
            /** Version */
            version: number;
            /** Case Id */
            case_id: string;
            /**
             * Form
             * @enum {string}
             */
            form: "ITR-1" | "ITR-4";
            /** Assessment Year */
            assessment_year: string;
            /** Mapping Version */
            mapping_version: string;
            /** Versions */
            versions: {
                [key: string]: unknown;
            };
            /** Created At */
            created_at: string;
            /**
             * Status
             * @enum {string}
             */
            status: "BLOCKED" | "STALE" | "AWAITING_CA_REVIEW" | "CHANGES_REQUESTED" | "APPROVED" | "FINALIZED";
            /** Stale */
            stale: boolean;
            /** Current */
            current: boolean;
            /** Review Version */
            review_version: number;
            /** Blocking Count */
            blocking_count: number;
            /** Mandatory Reviews Pending */
            mandatory_reviews_pending: number;
            /** Acknowledged Findings */
            acknowledged_findings: {
                [key: string]: string;
            };
            /** Confirmed Fields */
            confirmed_fields: {
                [key: string]: string;
            };
            /** Correction Requests */
            correction_requests: number;
            /** Correction Recipients */
            correction_recipients: string[];
            /** Approval Allowed */
            approval_allowed: boolean;
            /** Internal Finalization Allowed */
            internal_finalization_allowed: boolean;
            /** Approval */
            approval: {
                [key: string]: unknown;
            } | null;
            /** Finalization */
            finalization: {
                [key: string]: unknown;
            } | null;
        };
        /** ExportGate */
        ExportGate: {
            /** Id */
            id: string;
            /** Passed */
            passed: boolean;
            /** Message */
            message: string;
        };
        /** FieldDecision */
        FieldDecision: {
            /** Field */
            field: string;
            /**
             * Action
             * @enum {string}
             */
            action: "CONFIRM" | "CORRECT" | "REJECT";
            /** Reason */
            reason: string;
            /** Value */
            value?: string | null;
            /** Source Page */
            source_page?: number | null;
            /** Source Quote */
            source_quote?: string | null;
            /** Source Box */
            source_box?: number[] | null;
        };
        /** FieldReview */
        FieldReview: {
            /** Expected Revision */
            expected_revision: number;
            /** Decisions */
            decisions: components["schemas"]["FieldDecision"][];
        };
        /** Finding */
        Finding: {
            /** Code */
            code: string;
            /** Message */
            message: string;
        };
        /** HTTPValidationError */
        HTTPValidationError: {
            /** Detail */
            detail?: components["schemas"]["ValidationError"][];
        };
        /** InterestParts */
        InterestParts: {
            /** Savings */
            savings: string;
            /** Deposits */
            deposits: string;
        };
        /** KnowledgeIndex */
        KnowledgeIndex: {
            /** Document Id */
            document_id?: string | null;
        };
        /** KnowledgeSearch */
        KnowledgeSearch: {
            /** Query */
            query: string;
            /**
             * Space
             * @enum {string}
             */
            space: "CASE" | "OFFICIAL";
            /**
             * K
             * @default 5
             */
            k: number;
            /** Kind */
            kind?: string | null;
            /** Document Id */
            document_id?: string | null;
            /**
             * Strategy
             * @default HYBRID
             * @enum {string}
             */
            strategy: "HYBRID" | "SEMANTIC" | "KEYWORD";
        };
        /** OfficialExportRequest */
        OfficialExportRequest: {
            /** Intermediary City */
            intermediary_city: string;
            /** Reason */
            reason: string;
            /** Acknowledged Warnings */
            acknowledged_warnings?: "BALANCE_PAYABLE_SECTION_140A"[];
        };
        /** Page[ActivityItem] */
        Page_ActivityItem_: {
            /** Items */
            items: components["schemas"]["ActivityItem"][];
            /** Next Offset */
            next_offset: number | null;
        };
        /** Page[ClientSummary] */
        Page_ClientSummary_: {
            /** Items */
            items: components["schemas"]["ClientSummary"][];
            /** Next Offset */
            next_offset: number | null;
        };
        /** Page[DocumentSummary] */
        Page_DocumentSummary_: {
            /** Items */
            items: components["schemas"]["DocumentSummary"][];
            /** Next Offset */
            next_offset: number | null;
        };
        /** Page[WorkspaceCase] */
        Page_WorkspaceCase_: {
            /** Items */
            items: components["schemas"]["WorkspaceCase"][];
            /** Next Offset */
            next_offset: number | null;
        };
        /** PresumptiveDeclaration */
        PresumptiveDeclaration: {
            /** Business Kind */
            business_kind?: ("ELIGIBLE_BUSINESS" | "AGENCY" | "COMMISSION_OR_BROKERAGE" | "GOODS_CARRIAGE_44AE" | "SPECIFIED_PROFESSION" | "OTHER") | null;
            /** Profession */
            profession?: ("LEGAL" | "MEDICAL" | "ENGINEERING" | "ARCHITECTURE" | "ACCOUNTANCY" | "TECHNICAL_CONSULTANCY" | "INTERIOR_DECORATION" | "OTHER") | null;
            /** Receipt Buckets */
            receipt_buckets?: components["schemas"]["ReceiptBucket"][] | null;
            /** Declared Profit */
            declared_profit?: string | null;
            /** History 44Ad Reviewed */
            history_44ad_reviewed?: boolean | null;
            /** Disqualifying 44Ad Break Ay Start */
            disqualifying_44ad_break_ay_start?: number | null;
            /** Claims 44Ad Excluded Deduction */
            claims_44ad_excluded_deduction?: boolean | null;
            /** Sources */
            sources?: components["schemas"]["Source"][];
        };
        /** ProfileFacts */
        ProfileFacts: {
            /** Salary */
            salary?: boolean | null;
            /** Interest */
            interest?: boolean | null;
            /** Tax Credits */
            tax_credits?: boolean | null;
            /** Business */
            business?: boolean | null;
            /** Resident Individual */
            resident_individual?: boolean | null;
            /** Unsupported Income */
            unsupported_income?: boolean | null;
            /** Presumptive Eligible */
            presumptive_eligible?: boolean | null;
            /** Taxpayer Pan */
            taxpayer_pan?: string | null;
        };
        /** ProfileUpdate */
        ProfileUpdate: {
            /** Salary */
            salary?: boolean | null;
            /** Interest */
            interest?: boolean | null;
            /** Tax Credits */
            tax_credits?: boolean | null;
            /** Business */
            business?: boolean | null;
            /** Resident Individual */
            resident_individual?: boolean | null;
            /** Unsupported Income */
            unsupported_income?: boolean | null;
            /** Presumptive Eligible */
            presumptive_eligible?: boolean | null;
            /** Taxpayer Pan */
            taxpayer_pan?: string | null;
            /** Expected Revision */
            expected_revision: number;
        };
        /** ProjectionCheck */
        ProjectionCheck: {
            /** Source Id */
            source_id: string;
            /** Version */
            version: string;
            /** Url */
            url: string;
            /** Sha256 */
            sha256: string;
            /**
             * Status
             * @enum {string}
             */
            status: "NOT_CONFIGURED" | "VERIFIED_ARTIFACT" | "FILE_UNAVAILABLE" | "HASH_MISMATCH";
            /** Checked Fields */
            checked_fields: number;
            /** Failures */
            failures: {
                [key: string]: unknown;
            }[];
            /**
             * Scope
             * @constant
             */
            scope: "POPULATED_FIELDS_ONLY";
            /**
             * Full Return Validated
             * @constant
             */
            full_return_validated: false;
        };
        /** ReceiptBucket */
        ReceiptBucket: {
            /** Amount */
            amount: string;
            /**
             * Mode
             * @enum {string}
             */
            mode: "CASH" | "NON_ACCOUNT_PAYEE_CHEQUE_DRAFT" | "ACCOUNT_PAYEE_CHEQUE_DRAFT" | "ECS" | "RULE_6ABBA" | "OTHER" | "OUTSTANDING";
            /** Received On */
            received_on?: string | null;
        };
        /** ReturnAddress */
        ReturnAddress: {
            /** Residence Number */
            residence_number: string;
            /** Locality */
            locality: string;
            /** City */
            city: string;
            /** State Code */
            state_code: string;
            /** Pin Code */
            pin_code: string;
            /** Mobile */
            mobile: string;
            /** Email */
            email: string;
        };
        /** ReturnBankAccount */
        ReturnBankAccount: {
            /** Ifsc */
            ifsc: string;
            /** Bank Name */
            bank_name: string;
            /** Account Number */
            account_number: string;
            /**
             * Account Type
             * @enum {string}
             */
            account_type: "SB" | "CA" | "CC" | "OD" | "NRO" | "OTH";
            /** Use For Refund */
            use_for_refund: boolean;
        };
        /** ReturnDeclarationWrite */
        ReturnDeclarationWrite: {
            /** Expected Version */
            expected_version: number;
            details: components["schemas"]["ReturnDetails"];
            /** Basis */
            basis: string;
            /** Sources */
            sources?: components["schemas"]["Source"][];
        };
        /** ReturnDetails */
        ReturnDetails: {
            /** First Name */
            first_name?: string | null;
            /** Middle Name */
            middle_name?: string | null;
            /** Last Name */
            last_name?: string | null;
            /** Father Name */
            father_name?: string | null;
            /** Pan */
            pan?: string | null;
            /** Date Of Birth */
            date_of_birth?: string | null;
            address?: components["schemas"]["ReturnAddress"] | null;
            /** Alternate Contact Applies */
            alternate_contact_applies?: boolean | null;
            /** Aadhaar Applicable */
            aadhaar_applicable?: boolean | null;
            /** Employer Category */
            employer_category?: ("CGOV" | "SGOV" | "PSU" | "PE" | "PESG" | "PEPS" | "PEO" | "OTH" | "NA") | null;
            /** Representative Filing */
            representative_filing?: boolean | null;
            /** Seventh Proviso 139 */
            seventh_proviso_139?: boolean | null;
            /** Section 89 Relief */
            section_89_relief?: boolean | null;
            /** Verification Place */
            verification_place?: string | null;
            /** Bank Accounts */
            bank_accounts?: components["schemas"]["ReturnBankAccount"][] | null;
            salary_parts?: components["schemas"]["SalaryParts"] | null;
            interest_parts?: components["schemas"]["InterestParts"] | null;
            business?: components["schemas"]["BusinessSchedule"] | null;
            /** Credits */
            credits?: components["schemas"]["CreditDisclosure"][];
            /** Section 80C Instruments */
            section_80c_instruments?: components["schemas"]["DeductionInstrument"][];
            /** Form 10Iea Current Ack */
            form_10iea_current_ack?: string | null;
            /** Form 10Iea Old Ack */
            form_10iea_old_ack?: string | null;
            /** Form 10Iea Old Ay */
            form_10iea_old_ay?: ("2024-25" | "2025-26") | null;
            /** Form 10Iea Withdrawal Ack */
            form_10iea_withdrawal_ack?: string | null;
            /** Form 10Iea Withdrawal Ay */
            form_10iea_withdrawal_ay?: "2025-26" | null;
        };
        /** ReturnDraft */
        ReturnDraft: {
            /** Id */
            id: string;
            /** Version */
            version: number;
            /** Case Id */
            case_id: string;
            /**
             * Form
             * @enum {string}
             */
            form: "ITR-1" | "ITR-4";
            /** Assessment Year */
            assessment_year: string;
            /** Mapping Version */
            mapping_version: string;
            /** Versions */
            versions: {
                [key: string]: unknown;
            };
            /** Created At */
            created_at: string;
            /**
             * Status
             * @enum {string}
             */
            status: "BLOCKED" | "STALE" | "AWAITING_CA_REVIEW" | "CHANGES_REQUESTED" | "APPROVED" | "FINALIZED";
            /** Stale */
            stale: boolean;
            /** Current */
            current: boolean;
            /** Review Version */
            review_version: number;
            /** Blocking Count */
            blocking_count: number;
            /** Mandatory Reviews Pending */
            mandatory_reviews_pending: number;
            /** Acknowledged Findings */
            acknowledged_findings: {
                [key: string]: string;
            };
            /** Confirmed Fields */
            confirmed_fields: {
                [key: string]: string;
            };
            /** Correction Requests */
            correction_requests: number;
            /** Correction Recipients */
            correction_recipients: string[];
            /** Approval Allowed */
            approval_allowed: boolean;
            /** Internal Finalization Allowed */
            internal_finalization_allowed: boolean;
            /** Approval */
            approval: {
                [key: string]: unknown;
            } | null;
            /** Finalization */
            finalization: {
                [key: string]: unknown;
            } | null;
            /** Fields */
            fields: {
                [key: string]: components["schemas"]["ReturnField"];
            };
            /** Evidence Groups */
            evidence_groups: {
                [key: string]: {
                    [key: string]: unknown;
                }[];
            };
            /** Declaration */
            declaration: {
                [key: string]: unknown;
            } | null;
            /** Computation */
            computation: {
                [key: string]: unknown;
            };
            /** Eligibility */
            eligibility: {
                [key: string]: unknown;
            }[];
            /** Credit Schedule */
            credit_schedule: {
                [key: string]: unknown;
            }[];
            validation: components["schemas"]["ReturnValidation"];
            /** Statutory Sources */
            statutory_sources: {
                [key: string]: unknown;
            }[];
            export_capabilities: components["schemas"]["ReturnExportCapabilities"];
        };
        /** ReturnExportCapabilities */
        ReturnExportCapabilities: {
            /** Internal Json */
            internal_json: boolean;
            /** Human Summary */
            human_summary: boolean;
            /** Pdf Report */
            pdf_report: boolean;
            /** Official Itr Json */
            official_itr_json: boolean;
            /**
             * Official Export Status
             * @enum {string}
             */
            official_export_status: "BLOCKED_UNVERIFIED" | "AVAILABLE" | "NOT_EVALUATED";
            official_schema: components["schemas"]["ProjectionCheck"] | null;
            /** Official Blockers */
            official_blockers: string[];
            /**
             * Government Filing
             * @constant
             */
            government_filing: "UNSUPPORTED";
            /** Scenario */
            scenario: string | null;
            /** Levels */
            levels?: {
                [key: string]: unknown;
            } | null;
            /** Gates */
            gates?: components["schemas"]["ExportGate"][] | null;
        };
        /** ReturnField */
        ReturnField: {
            /** Key */
            key: string;
            /** Label */
            label: string;
            /**
             * State
             * @enum {string}
             */
            state: "MISSING" | "UNKNOWN" | "NOT_APPLICABLE" | "ZERO" | "DECLARED" | "COMPUTED";
            /** Value */
            value: unknown;
            /**
             * Redacted
             * @default false
             */
            redacted: boolean;
            /** Official Paths */
            official_paths: string[];
            /** Provenance */
            provenance: {
                [key: string]: unknown;
            };
        };
        /** ReturnFieldDetail */
        ReturnFieldDetail: {
            /** Key */
            key: string;
            /** Label */
            label: string;
            /**
             * State
             * @enum {string}
             */
            state: "MISSING" | "UNKNOWN" | "NOT_APPLICABLE" | "ZERO" | "DECLARED" | "COMPUTED";
            /** Value */
            value: unknown;
            /**
             * Redacted
             * @default false
             */
            redacted: boolean;
            /** Official Paths */
            official_paths: string[];
            /** Provenance */
            provenance: {
                [key: string]: unknown;
            };
            /** Evidence */
            evidence: {
                [key: string]: {
                    [key: string]: unknown;
                }[];
            };
        };
        /** ReturnFinding */
        ReturnFinding: {
            /** Id */
            id: string;
            /**
             * Severity
             * @enum {string}
             */
            severity: "BLOCKING" | "REVIEW" | "INFO";
            /** Message */
            message: string;
            /** Field */
            field?: string | null;
            /** Rule */
            rule?: string | null;
        };
        /** ReturnReadiness */
        ReturnReadiness: {
            /** Case Id */
            case_id: string;
            /** Assessment Year */
            assessment_year: string;
            /** Target Form */
            target_form: string;
            /** Generation Allowed */
            generation_allowed: boolean;
            /** Current Computation Status */
            current_computation_status: string;
            /** Return Declaration Version */
            return_declaration_version: number;
            /** Draft Id */
            draft_id: string | null;
            /** Draft Version */
            draft_version: number | null;
            /** Status */
            status: string;
            /** Stale */
            stale: boolean;
            /** Internal Finalization Allowed */
            internal_finalization_allowed: boolean;
            /** Official Export Allowed */
            official_export_allowed: boolean;
            /**
             * Filing Ready
             * @constant
             */
            filing_ready: false;
        };
        /** ReturnValidation */
        ReturnValidation: {
            /** Findings */
            findings: components["schemas"]["ReturnFinding"][];
            schema: components["schemas"]["ProjectionCheck"];
        };
        /** ReturnValidationView */
        ReturnValidationView: {
            /** Findings */
            findings: components["schemas"]["ReturnFinding"][];
            schema: components["schemas"]["ProjectionCheck"];
            draft: components["schemas"]["DraftSummary"];
        };
        /** Review */
        Review: {
            /**
             * Decision
             * @enum {string}
             */
            decision: "ACCEPT" | "CORRECT" | "REJECT" | "RECLASSIFY";
            /** Expected Revision */
            expected_revision: number;
            /** Reason */
            reason: string;
            /** Kind */
            kind?: string | null;
            /** Assessment Year */
            assessment_year?: string | null;
            /**
             * Evidence Confirmed
             * @default false
             */
            evidence_confirmed: boolean;
            /** Source Page */
            source_page?: number | null;
        };
        /** Revision */
        Revision: {
            /** Expected Revision */
            expected_revision: number;
        };
        /** SafeProfile */
        SafeProfile: {
            /** Salary */
            salary?: boolean | null;
            /** Interest */
            interest?: boolean | null;
            /** Tax Credits */
            tax_credits?: boolean | null;
            /** Business */
            business?: boolean | null;
            /** Resident Individual */
            resident_individual?: boolean | null;
            /** Unsupported Income */
            unsupported_income?: boolean | null;
            /** Presumptive Eligible */
            presumptive_eligible?: boolean | null;
        };
        /** SafeProfileUpdate */
        SafeProfileUpdate: {
            /** Salary */
            salary?: boolean | null;
            /** Interest */
            interest?: boolean | null;
            /** Tax Credits */
            tax_credits?: boolean | null;
            /** Business */
            business?: boolean | null;
            /** Resident Individual */
            resident_individual?: boolean | null;
            /** Unsupported Income */
            unsupported_income?: boolean | null;
            /** Presumptive Eligible */
            presumptive_eligible?: boolean | null;
            /** Expected Revision */
            expected_revision: number;
        };
        /** SalaryParts */
        SalaryParts: {
            /** Salary */
            salary: string;
            /** Perquisites */
            perquisites: string;
            /** Profit In Lieu */
            profit_in_lieu: string;
        };
        /** Source */
        Source: {
            /**
             * Document Id
             * Format: uuid
             */
            document_id: string;
            /** Revision */
            revision: number;
            /** Page */
            page?: number | null;
        };
        /** TaxpayerConfirmation */
        TaxpayerConfirmation: {
            /** Draft Version */
            draft_version: number;
            /** Body Sha256 */
            body_sha256: string;
            /**
             * Statement Version
             * @constant
             */
            statement_version: "M6A-TAXPAYER-1";
            /** Accepted */
            accepted: boolean;
        };
        /** ValidationError */
        ValidationError: {
            /** Location */
            loc: (string | number)[];
            /** Message */
            msg: string;
            /** Error Type */
            type: string;
            /** Input */
            input?: unknown;
            /** Context */
            ctx?: Record<string, never>;
        };
        /** WorkspaceCase */
        WorkspaceCase: {
            /** Id */
            id: string;
            /** Client Id */
            client_id: string;
            /** Client Name */
            client_name: string;
            /** Assessment Year */
            assessment_year: string;
            /**
             * Target Form
             * @enum {string}
             */
            target_form: "ITR-1" | "ITR-4";
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Stage
             * @enum {string}
             */
            stage: "COLLECT_DOCUMENTS" | "VERIFY_EVIDENCE" | "RECONCILE_CONFLICTS" | "REVIEW_COMPUTATION" | "REVIEW_RETURN" | "INTERNAL_FINALIZED" | "STALE" | "NEEDS_INFORMATION" | "READY_FOR_CA";
            /** Document Count */
            document_count: number;
            /** Pending Documents */
            pending_documents: number;
            /** Conflict Count */
            conflict_count: number;
            /** Evidence Status */
            evidence_status: string;
            /** Reconciliation Status */
            reconciliation_status: string;
            /** Computation Status */
            computation_status: string | null;
            /** Return Status */
            return_status: string;
            /** Draft Id */
            draft_id: string | null;
            /** Stale */
            stale: boolean;
            /** Finding Count */
            finding_count: number;
        };
        /** WorkspaceCounts */
        WorkspaceCounts: {
            /** Clients */
            clients: number;
            /** Cases */
            cases: number;
        };
        /** WorkspaceSession */
        WorkspaceSession: {
            /** Id */
            id: string;
            /**
             * Role
             * @constant
             */
            role: "CA";
            /**
             * Mode
             * @constant
             */
            mode: "LOCAL_SYNTHETIC_ONLY";
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    health_health_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    workspace_session_workspace_session_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["WorkspaceSession"];
                };
            };
        };
    };
    workspace_counts_workspace_counts_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["WorkspaceCounts"];
                };
            };
        };
    };
    list_workspace_clients_workspace_clients_get: {
        parameters: {
            query?: {
                has_cases?: boolean | null;
                limit?: number;
                offset?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Page_ClientSummary_"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_workspace_client_workspace_clients_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ClientCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ClientSummary"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    search_workspace_clients_workspace_clients_search_post: {
        parameters: {
            query?: {
                has_cases?: boolean | null;
                limit?: number;
                offset?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ClientSearch"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Page_ClientSummary_"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_workspace_client_workspace_clients__client_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                client_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ClientSummary"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_workspace_cases_workspace_cases_get: {
        parameters: {
            query?: {
                client_id?: string | null;
                limit?: number;
                offset?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Page_WorkspaceCase_"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_workspace_case_workspace_cases__case_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CaseDetail"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    workspace_activity_workspace_activity_get: {
        parameters: {
            query?: {
                kind?: "AUDIT" | "NOTIFICATIONS";
                case_id?: string | null;
                client_id?: string | null;
                limit?: number;
                offset?: number;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Page_ActivityItem_"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_case_cases_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CaseCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CaseView"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_case_cases__case_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    update_profile_cases__case_id__profile_patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ProfileUpdate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    update_workspace_profile_workspace_cases__case_id__profile_patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SafeProfileUpdate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CaseDetail"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    upload_batch_cases__case_id__documents_batch_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "multipart/form-data": {
                    files: string[];
                };
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_documents_cases__case_id__documents_get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
            };
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["Page_DocumentSummary_"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_document_cases__case_id__documents__document_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
                document_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_file_cases__case_id__documents__document_id__file_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
                document_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    review_document_cases__case_id__documents__document_id__review_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
                document_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["Review"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    review_fields_cases__case_id__documents__document_id__fields_patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
                document_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["FieldReview"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    retry_ocr_cases__case_id__documents__document_id__ocr_retry_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
                document_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["Revision"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_readiness_cases__case_id__readiness_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_notifications_cases__case_id__notifications_get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
            };
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    acknowledge_cases__case_id__notifications__notification_id__acknowledge_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
                notification_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_audit_cases__case_id__audit_get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
            };
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_financial_profile_cases__case_id__financial_profile_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    run_reconciliation_cases__case_id__reconciliation_run_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_reconciliation_cases__case_id__reconciliation_get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
                version?: number | null;
            };
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    resolve_conflict_cases__case_id__reconciliation__conflict_id__resolve_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
                conflict_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ConflictResolution"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_tax_eligibility_cases__case_id__tax_eligibility_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    evaluate_tax_eligibility_cases__case_id__tax_eligibility_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_tax_readiness_cases__case_id__tax_readiness_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_tax_declarations_cases__case_id__tax_declarations_get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
            };
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    record_tax_declaration_cases__case_id__tax_declarations_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DeclarationWrite"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    compare_tax_regimes_cases__case_id__tax_regimes_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_tax_computations_cases__case_id__tax_computations_get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
            };
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_tax_computation_cases__case_id__tax_computations_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_tax_computation_cases__case_id__tax_computations__computation_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
                computation_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    review_tax_computation_cases__case_id__tax_computations__computation_id__review_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
                computation_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ComputationReview"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_return_readiness_cases__case_id__return_readiness_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReturnReadiness"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_return_declarations_cases__case_id__return_declarations_get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
            };
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    save_return_declaration_cases__case_id__return_declarations_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ReturnDeclarationWrite"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_return_credit_events_cases__case_id__return_credit_events_get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
            };
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_return_drafts_cases__case_id__return_drafts_get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
            };
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DraftHistory"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_return_draft_cases__case_id__return_drafts_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReturnDraft"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_return_draft_cases__case_id__return_drafts__draft_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
                draft_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReturnDraft"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    validate_return_draft_cases__case_id__return_drafts__draft_id__validation_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
                draft_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReturnValidationView"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_return_field_cases__case_id__return_drafts__draft_id__fields__field_key__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
                draft_id: string;
                field_key: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReturnFieldDetail"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_return_evidence_cases__case_id__return_drafts__draft_id__evidence_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
                draft_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_return_reviews_cases__case_id__return_drafts__draft_id__reviews_get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
            };
            header?: never;
            path: {
                case_id: string;
                draft_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    save_return_review_cases__case_id__return_drafts__draft_id__reviews_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
                draft_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DraftDecision"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReturnDraft"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_return_summary_cases__case_id__return_drafts__draft_id__summary_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
                draft_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "text/plain": string;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    download_return_report_cases__case_id__return_drafts__draft_id__report_get: {
        parameters: {
            query?: {
                archive?: boolean;
            };
            header?: never;
            path: {
                case_id: string;
                draft_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/pdf": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_return_export_capabilities_cases__case_id__return_drafts__draft_id__export_capabilities_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
                draft_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReturnExportCapabilities"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    export_return_cases__case_id__return_drafts__draft_id__export_get: {
        parameters: {
            query?: {
                format?: "internal" | "summary" | "official";
            };
            header?: never;
            path: {
                case_id: string;
                draft_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_official_evaluation_cases__case_id__return_drafts__draft_id__official_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
                draft_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    download_official_candidate_cases__case_id__return_drafts__draft_id__official_candidate_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
                draft_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    get_taxpayer_confirmation_cases__case_id__return_drafts__draft_id__official_taxpayer_confirmation_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
                draft_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    confirm_official_representation_cases__case_id__return_drafts__draft_id__official_taxpayer_confirmation_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
                draft_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TaxpayerConfirmation"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    list_official_exports_cases__case_id__return_drafts__draft_id__official_exports_get: {
        parameters: {
            query?: {
                limit?: number;
                offset?: number;
            };
            header?: never;
            path: {
                case_id: string;
                draft_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    create_official_export_cases__case_id__return_drafts__draft_id__official_exports_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
                draft_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["OfficialExportRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    download_official_export_cases__case_id__return_drafts__draft_id__official_exports__export_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
                draft_id: string;
                export_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    index_knowledge_cases__case_id__knowledge_index_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["KnowledgeIndex"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    search_knowledge_cases__case_id__knowledge_search_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["KnowledgeSearch"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    query_assistant_cases__case_id__assistant_query_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                case_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AssistantQuery"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AssistantReply"];
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
}
