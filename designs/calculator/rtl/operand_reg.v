module operand_reg (
    input  wire        clk,
    input  wire        reset,
    input  wire        load_en,
    input  wire [15:0] in_data,
    output reg  [15:0] out_data
);

always @(posedge clk) begin
    if (reset)
        out_data <= 16'd0;
    else if (load_en)
        out_data <= in_data;
end


endmodule
